# サードパーティ ライセンス通知（Third-Party Notices）

ToolBoxは、以下のオープンソースソフトウェアを利用しています。各ソフトウェアの著作権は、それぞれの権利者に帰属します。

## 利用しているライブラリ一覧

| ライブラリ | ライセンス | 用途 |
|---|---|---|
| [Pillow](https://python-pillow.github.io/) | MIT-CMU | 画像処理全般 |
| [qrcode](https://github.com/lincolnloop/python-qrcode) | BSD | QRコード生成 |
| [pyzbar](https://github.com/NaturalHistoryMuseum/pyzbar/)（ラッパー） | MIT | QRコード読み取り |
| [ZBar](https://github.com/mchehab/zbar)（pyzbarが内部で使用するライブラリ本体） | **LGPL 2.1** | QRコード読み取り（デコード処理） |
| [ttkbootstrap](https://github.com/israel-dryer/ttkbootstrap) | MIT / Apache-2.0 / BSD-2-Clause | UIテーマ |
| [requests](https://requests.readthedocs.io/) | Apache-2.0 | HTTP通信（URL短縮） |
| [tkinterdnd2](https://github.com/Eliav2/tkinterdnd2)（ラッパー） | MIT | ドラッグ&ドロップ |
| [tkdnd](https://github.com/petasis/tkdnd)（tkinterdnd2が内部で使用するライブラリ本体） | BSD系 | ドラッグ&ドロップ（OS連携部分） |
| [winotify](https://github.com/versa-syahptr/winotify) | MIT | Windowsトースト通知 |
| [imageio-ffmpeg](https://github.com/imageio/imageio-ffmpeg)（ラッパー） | BSD-2-Clause | ffmpeg実行ファイルの取得・呼び出し |
| [FFmpeg](https://ffmpeg.org/)（imageio-ffmpegが同梱する実行ファイル本体） | **GPL v3** | 音声・動画のフォーマット変換 |
| [PyInstaller](https://pyinstaller.org/)（配布用exeのビルドにのみ使用、アプリ本体には同梱されません） | GPLv2+（配布物への商用利用を明示的に許可する例外条項付き） | 配布用exeのビルド |

上記のうち、MIT / BSD / Apache-2.0 のライブラリは商用・非商用を問わず利用・再配布が可能な緩やかなライセンスです。以下、コピーレフト系ライセンス（LGPL / GPL）が適用される2つのコンポーネントについて補足します。

## FFmpeg（GPL v3）について

ToolBoxの「フォーマット変換」機能は、`imageio-ffmpeg`パッケージ経由で取得したFFmpegの実行ファイル（`ffmpeg.exe`）を、別プロセスとして呼び出す形で利用しています。

- ToolBox本体はFFmpegを別プロセスとして起動するのみで、FFmpegのライブラリをプログラム内に直接リンクしていません。そのためToolBox自体のソースコードがGPLの対象になるものではないと考えていますが、**同梱しているFFmpeg実行ファイル自体はGPL v3が適用されます**。
- 使用しているビルド: `ffmpeg version 7.1-essentials_build`（[gyan.dev](https://www.gyan.dev/ffmpeg/builds/) 提供のWindows向けビルド）
- FFmpegのソースコードは [https://ffmpeg.org/download.html](https://ffmpeg.org/download.html) から、上記ビルドの元になったバイナリは [https://www.gyan.dev/ffmpeg/builds/](https://www.gyan.dev/ffmpeg/builds/) から入手可能です。
- ライセンス全文: [`licenses/GPL-3.0.txt`](licenses/GPL-3.0.txt)

## ZBar（LGPL 2.1）について

ToolBoxの「QR読み取り」機能は、`pyzbar`パッケージが同梱するZBarライブラリ（`libzbar-64.dll`）を動的に読み込んで利用しています。

- 動的リンクでの利用のため、ToolBox本体のソースコードをLGPLにする義務はないと考えていますが、ライセンス表記として本ファイルに明記します。
- ZBarのソースコード: [https://github.com/mchehab/zbar](https://github.com/mchehab/zbar)
- ライセンス全文: [`licenses/LGPL-2.1.txt`](licenses/LGPL-2.1.txt)

## PyInstallerについて

配布用の`.exe`ビルドには[PyInstaller](https://pyinstaller.org/)を使用していますが、PyInstaller自体はアプリケーションに同梱されるものではなく、ビルド時のツールとして使用しているのみです。PyInstallerのライセンスには「PyInstallerを使ってビルドした非フリー（商用含む）プログラムの配布を明示的に許可する」例外条項が含まれており、この点は問題ありません。
