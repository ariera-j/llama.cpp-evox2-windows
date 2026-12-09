# 再開手順

1. 固定main、R2C ZIP、候補ソース、両EXEとruntime、旧HOLDのlockと証跡を照合する。実機ではポリシーに従い現boot、binding、RAM・commit、P-MODE Performance、更新状態、イベント、named event、残留を確認する。
2. 同bootと固定観測構成では、変更範囲との対応を確認してR2BのB3-2とR2Cの正式pin無演算の実証を利用する。新たな不一致や未処置イベントは個別判定し、承認済み入力・段階を区別する。
3. 正式runの判定は REPORT.md と MANIFEST.json を参照する。HOLD時は失敗の証跡、両lockと停止条件を保全し、新たな隔離run-rootと個別承認を使用する。
4. HIP-5C-1準備資料は reference/hip-5c-1-allocation-plan.json。開始には総合PASS、現場条件と期限の確定、別途運用者承認が必要。

R2Cの正式単発は予約後の再取得でRAM先頭フレームが古くなり、worker起動前にHOLDした。R2Cの監視空白解消を継承し、予約後のadmission更新中にnative RAM tailを継続処理する接続を次工程で限定検証する。鮮度閾値、取得元時刻、単調性検査を維持する。正式pin、native RAM実フレーム、1,000 ms超のadmission再取得を同じ無演算試験で組み合わせ、worker起動前ゲートと旧HOLD保全を再確認する。R2CのHOLD rootsは再利用せず、実GPU単発は別の承認とする。
