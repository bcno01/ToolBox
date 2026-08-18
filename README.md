# ToolBox

音声・動画・画像の変換、画像リサイズ、QRコードの生成/読み取り、URL短縮をまとめたWindows向けデスクトップアプリです。

## 機能

- 🎵 **フォーマット変換**: 音声・動画ファイルを別形式に変換（動画→GIFも対応）
- 📐 **画像リサイズ**: 拡大・縮小 + フォーマット変換
- 📷 **QRコード生成**: URL/テキストからQRコード作成
- 🔍 **QR読み取り**: 画像/クリップボードからQRコードを読み取り
- ✂️ **URL短縮**: is.gd → v.gd → TinyURL の3段フォールバック

ドラッグ&ドロップに対応しており、処理が完了するとWindowsのトースト通知でお知らせします。

## ダウンロード

[Releases](https://github.com/bcno01/ToolBox/releases/latest) から`ToolBox.exe`をダウンロードしてください。インストール不要で、ダブルクリックするだけで起動します。

初回起動時に「WindowsによってPCが保護されました」という画面が表示された場合は、「詳細情報」→「実行」で起動できます（個人開発の未署名アプリのため表示されます）。

## 開発環境で実行する場合

```bash
pip install -r requirements.txt
python main.py
```

## ライセンス

本アプリが利用しているサードパーティライブラリのライセンスについては、[THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md) を参照してください。
