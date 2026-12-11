"""Build the review copy of the evaluated inter-run event register."""

import argparse
import csv
import re
from pathlib import Path


parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("classified_events", type=Path)
parser.add_argument("register", type=Path)
parser.add_argument("--prior-register", type=Path)
args = parser.parse_args()

significant_system_ids = {
    10010: "DCOMサーバー登録タイムアウト。対象CLSIDと停止・更新時刻を照合し、現bootで再発と関連機能を確認。",
    7034: "OpenSSHサービスの予期しない終了。シャットダウン境界と照合し、現bootのSSH持続性を確認。",
    24641: "BitLocker起動時の鍵取得エラー。過去と同型。現bootの暗号化とOS保護状態を画面で確認。",
    7000: "Google Updaterサービスのファイル欠損。過去と同型。競合負荷と更新の継続有無を確認。",
    2042: "Firewall設定読取拒否。過去と同型。現bootで保護状態を画面確認。",
    7023: "Downloaded Maps Managerの停止。過去と同型。現在の競合と対象経路への影響を確認。",
}
wer_checks = {
    "48719": "Edge Update OnLogonLaunchError、0x80070002。48720とReportId一致。Report.werの発生時刻・識別子を照合。",
    "48720": "Edge Update OnLogonLaunchError、0x80070002。48719とReportId一致。原報告の照合待ち。",
    "48727": "EdgeInstallerError、setup.exe、0x21f。48728とReportId一致。Report.werの発生時刻・識別子を照合。",
    "48728": "EdgeInstallerError、setup.exe、0x21f。48727とReportId一致。原報告の照合待ち。",
    "48804": "Edge Update OnLogonLaunchError、0x80070002。48805とReportId一致。別ReportIdの原報告を照合。",
    "48805": "Edge Update OnLogonLaunchError、0x80070002。48804とReportId一致。原報告の照合待ち。",
    "48866": "Edge Update OnLogonLaunchError、0x80070002。48867とReportId一致。別ReportIdの原報告を照合。",
    "48867": "Edge Update OnLogonLaunchError、0x80070002。48866とReportId一致。原報告の照合待ち。",
}
kb_steps = {"74014": "ダウンロード開始", "74079": "インストール開始", "74285": "インストール成功"}
new_findings = {
    ("System", "73983"): "GoogleUpdaterInternalService160.0.8193.0のサービス登録。旧版152.0.7933.0の欠損とは別に、新版の負荷が継続していないか確認。",
    ("System", "74045"): "GoogleUpdaterService160.0.8193.0のサービス登録。新版の競合負荷の有無を確認。",
    ("System", "74466"): "現bootの無線ドライバーのAssoc Timeout。現bootのSSH接続は成立。接続安定性と再発を確認。",
    ("Application", "48572"): "Windows Security Center停止。後続bootの状態と保護画面を確認。",
    ("Application", "48780"): "TrustedInstallerのCreateSession遅延開始。48781の完了と後続の更新状態を確認。",
    ("Application", "48781"): "TrustedInstallerのCreateSession処理は91秒で完了。現bootの残留処理を確認。",
    ("Application", "48810"): "Windows Security Center停止。System 74290の再起動要求との時系列を確認し、現bootの保護画面を確認。",
}


def assessment(row, updates):
    record, code = row["record"], int(row["event_id"])
    provider = row["provider"]
    if row["strict_class"] == "allowed_info":
        return "既存分類維持", "既存EventAuditの許可条件に一致。"
    if row["strict_class"] == "known_wer_repost":
        return "台帳一致・承認待ち", f"固定WER台帳のApplication {row['prior_record']} と照合成立。今回のレコードの処置は未承認。"
    if row["channel"] == "Application" and record in wer_checks:
        return "HOLD", wer_checks[record]
    if row["channel"] == "Application" and record == "48811":
        return "個別承認待ち", "VSSの0x8007045b。シャットダウン要求74290後、終了74314前に発生。現bootの継続影響を確認。"
    if row["channel"] == "System" and record in kb_steps:
        return "個別承認待ち", f"KB5143579の{kb_steps[record]}。System 74014、74079、74285を照合。"
    if row["channel"] == "System" and code in significant_system_ids:
        return "個別承認待ち", significant_system_ids[code]
    finding = new_findings.get((row["channel"], record))
    if finding:
        return "個別承認待ち", finding
    message = row["message"]
    if provider in {"Chrome", "Edge"} and code == 256 and "Garbage collection for extensions on file thread is complete" in message:
        return "個別承認待ち", "ブラウザー拡張のファイルスレッドGC完了通知。開始時にブラウザー負荷を確認。"
    if provider in {"Chrome", "Edge"} and code == 256 and "RLZ ping" in message:
        return "個別承認待ち", "ブラウザーのRLZ送信開始または成功通知。開始時にブラウザー負荷を確認。"
    if provider == "edgeupdatem" and code == 0 and message == "Service stopped.":
        return "個別承認待ち", "Edge Updateサービス停止通知。対応するWERと現bootの更新静止を個別確認。"
    if provider == "Microsoft-Windows-WindowsUpdateClient":
        related = updates.get((row["update_guid"], row["update_revision"]), [])
        success = [entry["record"] for entry in related
                   if entry["event_id"] == "19" and int(entry["record"]) >= int(record)]
        if row["update_guid"] and success and {entry["event_id"] for entry in related} >= {"44", "43", "19"}:
            return "個別承認待ち", (
                f"更新 GUID・revision が同じ取得範囲の成功 RecordID {success[0]} と照合。"
                "更新静止を確認してから当該レコードを個別審査。"
            )
        return "個別評価継続", "更新タイトル、開始・成功・後続負荷の対応を確認してから審査。"
    if row["level"] in {"1", "2", "3"}:
        return "個別評価継続", "イベント本文と前後の記録を照合し、現bootへの影響を確認してから審査。"
    return "個別評価継続", "取得した本文と時刻を保持。起動・終了・サービスの対応と現bootへの影響を個別確認。"


def review_text(text):
    if re.search(r"https?://|\b(?:token|password|secret|credential|authorization|api.key)\s*[:=]|\\Users\\|@|\\Device\\HarddiskVolume.*\\Users\\", text, re.I):
        return "[原本参照]"
    text = re.sub(r"\bNUCBOX[_-][\w-]+(?:\\[\w.-]+)?", "[ホスト/ユーザー]", text, flags=re.I)
    text = re.sub(r"\b\d{1,3}(?:\.\d{1,3}){3}\b", lambda match: "[ネットワーク値]" if all(int(part) <= 255 for part in match[0].split(".")) else match[0], text)
    return text[:420]


prior = {}
if args.prior_register:
    with args.prior_register.open(encoding="utf-8", newline="") as source:
        for row in csv.DictReader(source, dialect="excel-tab"):
            key = tuple(row[k] for k in ("channel", "provider", "event_id", "level"))
            prior.setdefault(key, []).append((row["record_id"], row["inter_run_assessment"]))

with args.classified_events.open(encoding="utf-8", newline="") as source, args.register.open("w", encoding="utf-8", newline="") as target:
    reader = csv.DictReader(source, dialect="excel-tab")
    writer = csv.DictWriter(target, fieldnames=[*reader.fieldnames, "proposed_disposition", "rationale", "prior_same_provider_id_level"], dialect="excel-tab")
    rows = list(reader)
    updates = {}
    for row in rows:
        if row["update_guid"]:
            updates.setdefault((row["update_guid"], row["update_revision"]), []).append(row)
    writer.writeheader()
    for row in rows:
        row["proposed_disposition"], row["rationale"] = assessment(row, updates)
        key = tuple(row[k] for k in ("channel", "provider", "event_id", "level"))
        # These links help locate analogous events. They confer no approval.
        row["prior_same_provider_id_level"] = " ".join(f"{record}:{reason}" for record, reason in prior.get(key, []))
        row["message"] = review_text(row["message"])
        row["update_title"] = review_text(row["update_title"])
        writer.writerow(row)
