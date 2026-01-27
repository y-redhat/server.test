#!/usr/bin/env bash
set -e  # エラーで停止
set -o pipefail

# 環境変数を設定
export PLAYWRIGHT_BROWSERS_PATH=/opt/render/.cache/ms-playwright
export PYTHONUNBUFFERED=1

echo "=== Pythonバージョン確認 ==="
python --version

echo "=== キャッシュディレクトリ作成 ==="
mkdir -p /opt/render/.cache/ms-playwright

echo "=== pipアップグレード ==="
pip install --upgrade pip setuptools wheel

echo "=== greenletを先にインストール（Python 3.13対応） ==="
# greenletを明示的にインストール
pip install "greenlet>=3.1.0" || {
    echo "greenlet 3.1.0のインストールに失敗しました。代替バージョンを試します..."
    pip install "greenlet>=2.0.3" || {
        echo "greenletのインストールに失敗しました。Python 3.12を使用することをお勧めします。"
        # Python 3.12へのダウングレードを提案
        exit 1
    }
}

echo "=== 依存関係インストール ==="
pip install -r requirements.txt

echo "=== Playwrightブラウザをインストール ==="
# まずplaywrightをインストール
pip install playwright
# ブラウザをインストール（キャッシュパスを指定）
playwright install --with-deps chromium

echo "=== インストール確認 ==="
python -c "import greenlet; print(f'greenlet version: {greenlet.__version__}')" || echo "greenletインポートエラー"
python -c "import playwright; print('playwrightインポート成功')" || echo "playwrightインポートエラー"

echo "=== 完了 ==="
