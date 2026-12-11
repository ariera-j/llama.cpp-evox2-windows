"""Record R1's pre-run proposals without changing EventAudit classifications."""

import csv
import sys
from pathlib import Path


notes = {
    74506: "VMIC時刻プロバイダーが非対応環境で停止したとの情報。先例System 73764と同じ通知。",
    74510: "IsolationSessionの開始種別が手動から自動に変更。74525で手動に復帰。",
    74511: "HEVC拡張の設定ハイブ履歴を更新。74512で同パッケージの導入成功。",
    74513: "Start Experiences AppのActivationStoreハイブ履歴を更新。74517で後継版の導入成功。",
    74516: "Start Experiences Appの設定ハイブ履歴を更新。74517で導入成功。",
    74520: "HEIF拡張の設定ハイブ履歴を更新。74521で導入成功。",
    74522: "Microsoft Store旧版のActivationStoreハイブ履歴を更新。74524で更新成功。",
    74525: "IsolationSessionの開始種別が自動から手動に復帰。74510と対応。",
    74526: "分離ユーザーモードのNULL trustlet起動。STATUS_SUCCESS。",
    74527: "分離ユーザーモードのNgcIso trustlet起動。STATUS_SUCCESS。",
    74528: "VMIC時刻プロバイダーの情報通知。74506および先例73764と同じ内容。",
    74529: "System 74527と同じId 6・PID 11136のtrustletがSTATUS_SUCCESSで停止。運用者がこのRecordIDをB3-2と正式check前に個別承認。",
    48930: "VSSがアイドルタイムアウトで正常に停止。前回適格化のApplication 48518と同型。",
    48938: "旧HEVC拡張のDeleteMachineFolderで対象パス不在。System 74512で導入成功。",
    48939: "旧Start Experiences Appのis言語splitのDeleteMachineFolderで対象パス不在。System 74517で導入成功。",
    48940: "旧Start Experiences Appのx64本体のDeleteMachineFolderで対象パス不在。System 74517で導入成功。",
    48941: "旧Start Experiences Appのja言語splitのDeleteMachineFolderで対象パス不在。System 74517で導入成功。",
    48942: "旧HEIF拡張のDeleteMachineFolderで対象パス不在。System 74521で導入成功。",
    48943: "旧Microsoft Store 22611.1401.6.0のDeleteMachineFolderで対象パス不在。System 74524で更新成功。",
}
wer_pairs = {
    48719: ("48719/48720", "19:10:41.2669732", "Edge Update、0x80070002、前boot"),
    48720: ("48719/48720", "19:10:41.2669732", "Edge Update、0x80070002、前boot"),
    48727: ("48727/48728", "19:12:33.5949643", "Edge Installer、0x21f、前boot"),
    48728: ("48727/48728", "19:12:33.5949643", "Edge Installer、0x21f、前boot"),
    48804: ("48804/48805", "19:18:50.8324074", "Edge Update、0x80070002、前boot"),
    48805: ("48804/48805", "19:18:50.8324074", "Edge Update、0x80070002、前boot"),
    48866: ("48866/48867", "19:21:42.4398576", "Edge Update、0x80070002、現boot"),
    48867: ("48866/48867", "19:21:42.4398576", "Edge Update、0x80070002、現boot"),
}
past = {
    "OS-BOOT-AND-HOST-STATE": "起動・終了時のホスト状態通知。本文と起動・終了境界を根拠とする。",
    "SHUTDOWN-AND-LOG-TRANSITION": "起動・終了・ネットワークまたはイベントログの遷移通知。本文と時刻を保持。",
    "TRUSTLET-TIME": "trustletや時刻サービスの状態。起動・終了および状態コードを保持。",
    "SPP": "Software Protectionの起動・ポリシー・状態通知。既存許可に当たらない分類を保持。",
    "SERVICE-START-STOP": "本文に記録されたサービスの開始・停止・ライフサイクル。",
    "DCOM-ACTIVATION": "COMローカル起動またはアクティブ化権限。実機のP-MODEタスクCOMと観測は成立。",
    "APPX-STATE": "AppXまたは状態ファイルの処理。更新成功記録や後続の保護状態と照合。",
    "DATA-SHARING-RECOVERY": "ESENTの接続・回復・終了系列。本文の処理対象を保持。",
    "BOOT-SECURITY": "ブート時の保護関連通知。現在のFirewall全プロファイルON、WinDefendとWdFilter稼働を確認。",
    "SHUTDOWN-ISSUES": "終了時ログオフ通知。対応するUser32の終了要求とKernel-General 13を参照。",
    "SECURITY-UPDATE": "セキュリティ保護の状態変化。現在のWinDefend、WdFilter稼働を確認。",
}


source, output = map(Path, sys.argv[1:])
with source.open(encoding="utf-8", newline="") as src, output.open("w", encoding="utf-8", newline="") as dst:
    reader = csv.DictReader(src, dialect="excel-tab")
    writer = csv.DictWriter(dst, fieldnames=[*reader.fieldnames, "r1_proposal"], dialect="excel-tab")
    writer.writeheader()
    for row in reader:
        number = int(row["record"])
        if number in wer_pairs and row["channel"] == "Application":
            pair, time, scope = wer_pairs[number]
            note = f"原報告 {pair}、{time} JST、{scope}。IntegratorReportIdentifier欠測、分類維持。"
            if number in (48866, 48867):
                note += "過去事象の補完手順は適用外。R2F-B-R1と同様の事前個別処置を運用者判断に付す。"
            else:
                note += "ReportIdentifier・署名・時刻を照合。承認対象を当該ペアに限定。"
        elif number in notes:
            note = notes[number] + " 当該レコードを事前処置の承認対象とする。"
        elif row["proposed_disposition"] == "個別評価継続" and row["prior_same_provider_id_level"]:
            categories = sorted({item.split(":", 1)[1] for item in row["prior_same_provider_id_level"].split()})
            note = " ".join(past[category] for category in categories if category in past)
            note += " 記載の本文・時刻・同型の先例を確認対象とし、当該レコードの個別処置を提案。"
        elif row["strict_class"] == "allowed_info":
            note = "既存の許可条件と分類を保持。個別例外不要。"
        else:
            note = row["rationale"]
        row["r1_proposal"] = note
        writer.writerow(row)
