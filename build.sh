#!/usr/bin/env bash
set -e  # エラーで停止

# 環境変数を設定
export PLAYWRIGHT_BROWSERS_PATH=/opt/render/.cache/ms-playwright

# 依存関係インストール
pip install -r requirements.txt

# Playwrightブラウザをインストール
playwright install --with-deps chromium
