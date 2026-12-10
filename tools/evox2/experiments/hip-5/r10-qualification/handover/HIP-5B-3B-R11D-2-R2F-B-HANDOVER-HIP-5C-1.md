# HIP-5C-1 引き継ぎ

**開始不可。** R2F-B は新 boot とイベント差分で HOLD。現 boot のイベント処置、適格化再開の個別承認、新規 run-root での正式 check と small-2-valid の正式 PASS、成果物レビュー、HIP-5C-1 の別途開始承認が必要。

## 再利用できる成果

固定後継 EXE、固定 read-only probe、R11〜R2E の検証済み観測・監督契約、R2F-A のオフライン 91 PASS、R2F-B の限定修正と関連回帰 15 PASS、39 件の固定台帳と反実仮想 replay を再利用できる。R2E の実演算 exit 0、51,200 点一致、56 モジュール・必須 16 DLL のパス一致は既存証跡に保存済み。正式実機判定は HOLD。

| 対象 | パスと SHA-256 |
|---|---|
| R2F-B 実機 run-root と候補 import | 未作成・未使用。ローカル候補は ZIP 内 `candidate-source/`。30 ファイルの pin は `evidence/candidate-source-pins.tsv` |
| R2F-B events.py | `candidate-source/r1/events.py`、`89644998389b4fad39dd1678d8630cb192ec86390ed547ad806b7fb1a57ac44d` |
| 後継 EXE | `C:\llama-build\automation\d53r11c\runtime\evox2-pp-a0.exe`、`b7f6ccbc41768f389a1b63da0bc92e1da7a051c402d373a9e1448723c9196ff5` |
| 固定 probe | `C:\llama-build\automation\d53r6c\probe\ro_gpu_qual_probe.exe`、`e7fe46edec68437704e3ef1bc58ed8dec17d88bb1e243045130703420574ca49` |

現 boot 73551／FILETIME 134413751685000000、System 73759、Application 48512。新 binding は未確立。空き RAM 26,216,656,896 B、commit 10,341,203,968 B／limit 137,060,225,024 B は読み取り専用事前確認時の値。GPU 占有と Performance の新 boot 確認は未実施。旧 boot 73337／LUID `luid_0x00000000_0x0000d831` の binding と承認は再利用不可。

承認の再利用には同一 boot、対象・ハッシュ・状態の一致、有効期間内かつ既存の承認範囲内である証拠が必要。boot、ハッシュ、状態、鮮度、対象範囲のいずれかが変われば再確認し、GPU 起動の正式承認を個別に得る。

balanced512-fixed は既存計画上 T=1024、E=512、warmup 0、samples 1、2 op、device 1,186,283,776 B、host 339,935,272 B、charge 1,526,219,048 B。実行期限 60 秒は仮置き。PModeTaskLimit 74／最大 96 の適格性、時間計測境界、数値参照、RAM／commit／回復と終了監査を正式開始前に照合する。条件と既存証跡の参照先は以下。

- [R11〜R2E 累積記録](https://github.com/ariera-j/llama.cpp-evox2-windows/blob/317d2b25f92fd430e08bd7b8ddaf8c59ab97cd50/docs/evox2/ROCMFP4-FAST-PLE16-HIP-5B-3-R11-R2E-CUMULATIVE-20261210.md)
- [BENCHMARK-RULES](https://github.com/ariera-j/llama.cpp-evox2-windows/blob/317d2b25f92fd430e08bd7b8ddaf8c59ab97cd50/docs/evox2/automation/BENCHMARK-RULES.md)
- [R2E 監督ツール・テスト・証跡](https://github.com/ariera-j/llama.cpp-evox2-windows/tree/317d2b25f92fd430e08bd7b8ddaf8c59ab97cd50/tools/evox2/experiments/hip-5/r10-qualification)
