# 新bootのGPU再適格化

2B-1R BUILD 35,933 B・外部SHA `65b919f8e91a9a1ff42ed0acd3c303fdc977e1c29e9ec6f07b409e51cf548bf7`・内部14/14、2B-2 QUALIFICATION 114,528 B・外部SHA `865cdfa1cd74d80ab1c64c78affbab9b6ad42aa08a49c29c8911c2dec22c9ad4`・35件中34/34を照合した。 `2B-1R pin`（`evidence/gpu/2B-1R/B3-ID-R1-PIN-MANIFEST.tsv`、非公開証跡・`main` 未収録） · `2B-2資格結果`（`evidence/gpu/2B-2/HIP-I3-C3-C2A-2B-2-QUALIFICATION.md`、非公開証跡・`main` 未収録）

| 再利用 | 固定値・成功資料 |
|---|---|
| WDDM BDF `wddm-adapter-address.exe` | 156,672 B SHA `d6391c7bbe67d587c6737f1ea1fd2ee3ab874aeace80ec13b8a69ede100d97ad`。2B-1Rでbuild、2B-2のraw/wddm-probe.jsonで照合・実行した経路 |
| WDDM 物理数 `wddm-physical-count.exe` | 156,672 B SHA `3a1c7ba41e865d1da124bed2fea19c65fa0b9ccb6ff6475b5e90ba695385e57a`。旧C2Bでopen/query/close=0、physical_adapter_count=1 |
| B3 ADLX opt-in EXE | 83,456 B SHA `485582503bd3d351c662a2219b39960ad17b432d122efe9a4d2dc8cdeadf3d78`。固定 `probe_hip_i3_adlx.py` SHA `4b45fa0051ce689a52441e8dfe236fcec1e1291aa98fe92dd612501dabc7bb1e` |
| HIP DLL | 2B-2 `raw/hip-probe.json` の実ロード先と SHA `546fb3d6e2d2194a9526fb94ec2fd3aa5b92a48a7595f04efece80162047ef69`。HIP probeは列挙と識別の部分を使う |
| 旧binding | SHA `9b3d741db72bdaf27b0cb7c0ac6959674d8b65210d4d678b02526e8bd08f6a24`、464 B。旧B3実機と同一。既存live capsuleと一緒に保全 |
| 読取り補助 | 2B-2の `Get-C2A2B2GpuProbe.ps1`、 `hip_probe.py`、 v3の `verify_adlx_clock_qualification`。主関数全体は旧boot・旧LUID・配置等の条件を含むので読取り部分のみ切り出して使う |

1. R4AのBと配置後のprocess gateが通ってから、同じbootでRAM/commit、Performance（Method 2）、VRAM、System/Applicationカーソルを確認する。固定B3の下限16 GiB／4 GiBとその他の運用閾値を保持する。
2. DXGIの現在のLUIDと全候補、PDHの一致、SetupAPIの完全PCI instance/BDF/segment、DriverVersion/DriverDate/Providerを記録する。既存WDDMアドレスEXEを現LUIDで実行し、同じLUIDの物理アダプター数を別プローブで1と確認する。HIPは現device countと各BDFを収集する。BDF三者とPCI経路を関連付け、software/remoteやsegment不明・複数対応はHOLD。旧LUIDと同じことを要件にしない。 [D3DKMTのLUID対応](https://learn.microsoft.com/en-us/windows-hardware/drivers/ddi/d3dkmthk/nf-d3dkmthk-d3dkmtopenadapterfromluid) · [D3DKMT query](https://learn.microsoft.com/en-us/windows-hardware/drivers/ddi/d3dkmthk/ne-d3dkmthk-_kmtqueryadapterinfotype)
3. 各バイナリと実依存DLLの正規パス、サイズ、SHA-256、ファイル版、採取方法を保存する。ADLXの実ロードruntime DLL、D3DKMT経路のGdi32と確認できる実使用DLL、HIPの実ロードDLLを別々に特定する。先の成果物から完全に確定できるのは表のEXEとHIP DLL pin。ADLX/D3DKMTのロードDLL pinは現bootで根拠を取得し、承認済み一覧と照合する必要がある。EXEとDLLのpinを取り違えない。既存候補が一致すれば再ビルドを要さない。
4. 現bootのADLX runtime版と同じGPUオブジェクトの `PNPString` を取得し、SetupAPI全instanceと比較する。成功した20秒/2秒、50 ms polling、30秒deadline、11行、>10秒の区間、実exit 0・forcedなし、UTC/QPC/tick anchorと到着時刻の既存ルールを維持する。v3 checkerにraw CSV、clock.jsonl、arrivals.jsonl、exit、stdout/stderrを渡し、固定 `Clock.add()`、範囲と鮮度を適用する。旧bootのtick anchorを混用しない。 [AMD PNPString](https://gpuopen.com/manuals/adlx/adlx-sdk-references/adlx-interfaces/gpu/iadlxgpu/pnpstring/)
5. GPU作業の前後にboot、System/Applicationイベント、RAM/commit/VRAM/P-MODE、残留を閉じる。 `adapter-binding.candidate.json` を新しい原証跡一式に保存し、既存の `check_binding` と現bootで検証する。 `gpu-review.json` に同じR4Aのboot、run、時刻、両カーソル、environment再取得、raw証拠のハッシュ付き参照、hardware、独立レビュー状態を記録する。bindingの更新はR4Bの個別承認後。旧active bindingはR4Aで読み取り照合する。

R4は旧2B-2 rawをオフライン再判定した。現在のGPU値と時計はR4Aで新規採取する。2B-2の成功を異なるbootの資格に持ち込まない。
