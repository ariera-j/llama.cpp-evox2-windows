# B5 Windows イベント・presence 適格化

**読み取りと照合は PASS。単発 PowerShell presence の250 ms周期利用は HOLD。** PS5.1 parser が両 collector を受理した。

## イベント

- System と Application の oldest と開始・終了カーソルを保存。両チャネルの新規イベントは0件。
- 実データ取得の対照として各チャネルの既存末尾1件を読んだ。System は Kernel-General ID 1、Application は Windows Error Reporting ID 1001、いずれも Level 4。原 XML から RecordID、provider、id、level を個別に照合。2件とも開始前カーソルに含まれる。厳密 classifier では歴史差分の二件を safety_hold に分類し、台帳と許可規則を維持した。
- 実データのメッセージ、原 XML、metadata を保全。WER 本文には日本語の応答フィールドと過去日付を示す minidump 名がある。ダンプ実体は読んでいない。今回の有限差分の package/version/correlation は空。JA の SPP 対照と相関フィールド付きの実 Defender 更新は取得していない。言語差・相関不能・取得拒否・部分欠損は既存 replay の検証範囲。事前・事後の観測で意図的なログ変更は行わなかった。
- 空差分の collector 起動から戻りは299 ms、QPC capture から戻りは119 ms。QPC capture は親計測の開始・終了区間に入った。 [歴史差分の原記録（原版）](../SOURCE-MANIFEST.tsv) · [分類と試験区間](results/evidence-analysis.json)

## Presence

fixture 作成前に対象なし。無害な Python が稼働中は PID と Creation FILETIME が親ハンドルの観測と一致し、`<試験用 named event>` を OpenEventW で検出できた。child exit 後と event handle 解放後は対象・named event とも0。B6 の冷間3回でも競合・残留は0。既存他プロセスへの停止操作は0件。意図的なアクセス拒否は未実施。 [fixture 稼働時（原版）](../SOURCE-MANIFEST.tsv) · [解放時（原版）](../SOURCE-MANIFEST.tsv)

冷間起動を含む所要は327／328／347 ms、QPC capture から返却時の age は154／154／160 ms。単発読取はいずれも1秒 freshness 内。毎回 PowerShell 起動する方法では250 ms周期に収まらないため、次の接続レビューでは PS5.1 常駐 producer の単発起動、QPC capture の発行、実 cadence と欠測故障注入を限定案として比較する。閾値を変更せず、live で RAM/GPU/event より新しい presence を揃えられるか検証を残す。 [時刻の原記録（原版）](../SOURCE-MANIFEST.tsv)
