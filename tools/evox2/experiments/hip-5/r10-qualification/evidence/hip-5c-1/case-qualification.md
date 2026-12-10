# ケース契約と事前照合

固定名はbalanced512-fixed、EXEのdistributionはbalanced-fixed、modeはtiming。seed 1、T 1024、E 512、K 640、M 2560、slot 10、pitch 2048 B、offset 0、first_step 0、warmup 0、samples 1。全512 expertに20列ずつ、計10,240有効slotを `(10*t+s) mod 512` で割り当てる。WはFAST型101、X/YはF32、IDはI32。個別shape・stride・fingerprintはCPU-only planとcapsuleに記録した。Windows固定EXEによるplan、保存済みR2B plan、HIP-5B-1の既存CPU-onlyバイナリによるplanはすべて一致した。比較バイナリを再ビルドしていない。

計画はcold 1回とsteady欄の1回。既存のtimingモードは同じ最終scheduleの検証replayを1回追加し、合計3 dispatch。入力準備後からbackend stream sync復帰までの同期済みwallが `ops.csv` の各op時間。CPU比較用replayは `validation_replay_ms` として分離する。whole workerと `main_to_summary_ms` も別区間。

Y全体26,214,400要素の有限性と、独立FP64基準1,546点を検査する。全slotが有効なのでsentinel対象は0。許容誤差は既存の `1e-7 + γ(2K) Σ|wᵢxᵢ|`、`γ(n)=n·2^-24/(1−n·2^-24)`。CPU-only referenceとfingerprintsを本ケースで取得し、正式worker内の照合契約を維持する。

device 1,186,283,776 B、host 339,935,272 B、charge 1,526,219,048 B、各予算2 GiB。CPU-only fingerprint生成は0.84秒、FP64参照は0.06秒。計画はcold・計時対象・検証replayの3 dispatchに限定され、既存のGPU演算の所要時間は初回計測に委ねる。worker上限60秒は既存Gateの上限内で冷間初期化・転送・照合を含めて設定し、上限超過時は既存HOLDに従う。PModeTaskLimitは既存式 `1 + ceil((60000 + 30000 + 12000) / 1400) = 74`（設定上限96）。GPU合成上限1000 ms、P-MODE応答上限2500 msなど既存監視期限を使用する。

同一bootのB3-2を再利用した。現在のPDH GPUメモリ値は前回と一致。B3-2と前回正式終端の余裕に加え、RAM／commitの現値を照合した。GPU budget・usageとHIP freeの最新値は、既存connectorが承認済み起動内でworkerのadmission前に取得し、要件を下回れば起動を拒否する。候補30ファイル、launcher、汎用check、依存バイナリのコード変更なし。
