# HIP-5C-2C-A〜B-5: FAST MMQ 限定試作（7.1024× 高速化）保存索引

- **工程**: `HIP-5C-2C-A`（設計）→ `HIP-5C-2C-A-OPUS-REVIEW`（独立設計レビュー）→ `HIP-5C-2C-B-1`（Linux オフライン実装）→ `B-2`（Windows ビルド・ISA 静的適格化）→ `B-3`（実機 B3-2 適格化・GPU 数値検証 7/7 PASS）→ `B-4`（初回 A/B 各 1 プロセス PASS）→ `B-5`（再現性確認 A/B 各 3 独立プロセス・steady 計 120 点 PASS）
- **基準リポジトリ**: `https://github.com/ariera-j/llama.cpp-evox2-windows/` (`main` `1918224594fa7478199f06d6bbf11ab48f117905`, tree `ed18ba32768c62c119537a7c6f70d50dc15ef5bd`)
- **判定**: **PASS（試作限定 Stage 1 数値契約・単一演算 `balanced512-fixed` 限定）**。実モデル全体 PP `tok/s` 改善率・製品品質・製品統合は **未判定 / 未着手**。

## 1. 確定性能サマリー（B-5 再現性確認）

条件: `balanced512-fixed` (`T=1024`, `E=512`, `K=640`, `M=2560`, `S=10`, `seed=1`, `pitch=2048`, `offset=0`, `cold=1`, `warmup=5`, `steady=20`, `replay=1`), 独立 6 プロセス（実行順 `A1 -> B1 -> B2 -> A2 -> A3 -> B3`）, 同一 boot (`75002`)・同一監督版 (`d53c2cb3r3`)・P-MODE `Performance` (Method ID 2)。1 op = `33.554432 GFLOP`, `10,240` routed slots。

| Process | Cold (ms) | Steady median (ms) | CV | Output hash |
|---|---:|---:|---:|---|
| A1 (`d53r11c`) | 180.4209 | 46.16050 | 0.961% | `1cf617311d189595` |
| B1 (`d53c2cb`) | 7.1723 | 6.51590 | 6.618% | `bb9fc9a69beade02` |
| B2 (`d53c2cb`) | 7.2889 | 6.44340 | 1.505% | `bb9fc9a69beade02` |
| A2 (`d53r11c`) | 183.4490 | 46.14545 | 1.042% | `1cf617311d189595` |
| A3 (`d53r11c`) | 172.8672 | 46.58740 | 1.453% | `1cf617311d189595` |
| B3 (`d53c2cb`) | 7.2130 | 6.49930 | 1.748% | `bb9fc9a69beade02` |

- **代表値（プロセス中央値の中央値）**: A **`46.16050 ms`** vs B **`6.49930 ms`** → **`7.1024×`** 高速化（演算時間削減率 **`85.9202%`**）。
- **全 60 点プール中央値比**: `46.30535 / 6.48780 ms` = **`7.1373×`**。
- **ペア別**: A1/B1 `7.0843×` / A2/B2 `7.1617×` / A3/B3 `7.1681×`。
- **プロセス間 CV**: A `0.542%` / B `0.586%`。実効 GFLOP/s: `726.91` / `5,162.78`。Routed slots/s: `221,834.7` / `1,575,554.3`。
- **外れ値の扱い**: B1 の第 3 点 `8.4285 ms` も除外せず採用（原因未確定）。旧代表値 `46.4916 ms` 比は `7.1533×` だが、正式比較は同一 boot の `7.1024×` を使用する。

## 2. 数値契約（二段階分離）

- **A（baseline）**: 既存元 F32 FP64 参照（`1,546/1,546` 一致）。
- **B（FAST MMQ 試作）**: 運用者承認済みの試作限定 **Stage 1 Q8_1 FP64 参照**（`1,546/1,546`, `max_bound_fraction = 0.03599704`, 全 `26,214,400` 要素有限, `mismatch=0`, `nonfinite=0`, `sentinel_mismatch=0`）および **Stage 2 元 F32 差分統計**（`RMS = 0.275295`, `max_abs = 0.926682`, `cosine = 0.99999343`, `p99_rel_nonzero_ref = 0.185343`）。B の全 3 プロセスで `verify_mmq_sidecar.py` 監査 PASS。
- **GPU 数値検証（B-3）**: 診断版 4 件（`small-valid`, `small-edges`, `small-sentinel`, `balanced-fixed`）＋通常版 3 件の **7/7 PASS**。診断版 `balanced-fixed` で 26,416 件の 0.5 丸めタイを含む全有効列の CPU/GPU q 値・scale bits 一致を確認。

## 3. ディレクトリ構成

| パス | 内容 |
|---|---|
| `design/a/` | `HIP-5C-2C-A` 事前調査・実装計画・検証計画・参照一覧 |
| `design/opus-review/` | `HIP-5C-2C-A-OPUS-REVIEW` 独立レビュー（Opus 5.5 Medium → Neon 4 Medium 途中引き継ぎ）・必須修正一覧 |
| `proto/` | `HIP-5C-2C-B-1` 試作ソース一式（`pp-source/fast_mmq_proto.{h,hip}` 等）、`pp-a0.patch`、`verify_mmq_sidecar.py`、`NUMERIC-CONTRACT.md`、`BUILD-WINDOWS.md`、`tests/`、オフラインログ |
| `build/` | `HIP-5C-2C-B-2` Windows ビルドマニフェスト（`PP-A0-BUILD-MANIFEST.json` 公開サニタイズ版）、`runtime-pins.tsv`、dumpbin/ISA 静的検査結果 |
| `gpu-numeric/` | `HIP-5C-2C-B-3` GPU 数値検証 7/7 結果（`runs/01..07/`） |
| `ab-initial/` | `HIP-5C-2C-B-4` 初回 A/B 比較結果 |
| `reproducibility/` | `HIP-5C-2C-B-5` 再現性確認（`steady-120.csv`, `ops-all.csv`, 各種統計, `runs/{a2,a3,b2,b3}/`, `history/`, `admission/`, `final-cursors.json`） |
| `HOLD-PRESERVATION.md` | B-3〜B-5 で発生した HOLD の原因・保全先・再開条件 |
| `HANDOVER-HIP-5C-2C-C.md` | 次工程 `HIP-5C-2C-C` への引き継ぎ |
| `SOURCE-MANIFEST.tsv` | 原本 SHA-256、公開コピー SHA-256、除外項目の保全先対応表 |
| `SHA256SUMS` | 本ディレクトリ配下全公開ファイルの SHA-256 |

## 4. 原本 ZIP 保全先（`/srv/evox2-handover/`）

| 工程 | ファイル名 | 外側 SHA-256 |
|---|---|---|
| 2C-A 設計 | `HIP-5C-2C-A-REVIEW-20261212.zip` | `9f5a37fed800317add8e1459ef1ef8eb12c875f611f6aab89c48c41b81b8aaf9` |
| 2C-A レビュー | `HIP-5C-2C-A-OPUS-REVIEW-20261212.zip` | `5746887d1efbfd0000c30566df7cc3474e834e4c3db98f2f915762ca0f232dd5` |
| B-1 実装 | `HIP-5C-2C-B-1-REVIEW-20261212.zip` | `871dfe978a1b1cb00d1547b423669bf4870472a4a74dcb8fa2216d5fb0adfd85` |
| B-2 ビルド | `HIP-5C-2C-B-2-REVIEW-20261212.zip` | `774049768bc917cea9eeaae586294fbd1239969d3dcf11f2bea9da69a3daca26` |
| B-3 GPU 検証 | `HIP-5C-2C-B-3-REVIEW-20261212.zip` | `3dc8ab418adda007383edb606a8a80412dde18d562146fd3a4e2516dcd9fa37b` |
| B-4 初回 A/B | `HIP-5C-2C-B-4-REVIEW-20261212.zip` | `fd7c8ce7f0ceb15154b6ffd6512172bda086df15df038197426690dc81cee00b` |
| B-5 再現性 | `HIP-5C-2C-B-5-REVIEW-20261212.zip` | `47f93e91cc39d68ad2a6d933b38a76bbdb0f945a12f9126ada268eaaf1d19b21` |
