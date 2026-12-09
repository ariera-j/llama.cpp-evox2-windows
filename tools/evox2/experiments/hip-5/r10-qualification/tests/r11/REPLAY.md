# オフライン再現

検証済みR2CとR2DレビューZIPから候補ソースを取り出し、絶対パスを指定する。fixtureはR2D ZIP内の保存済み応答と同じバイト列。合成presenceと未記録の受信時刻は試験コードに記載。

```sh
R2C_CONNECT=/path/to/r2c/candidate-source/live/connect.py \
R2D_CONNECT=/path/to/r2d/candidate-source/live/connect.py \
python3 -B -m unittest discover -s tests -v
python3 -B -m unittest discover -s terminal-tests -p test_terminal_publication.py -v
```
