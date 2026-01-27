#!/usr/bin/env bash
set -e

# 環境設定
export PLAYWRIGHT_BROWSERS_PATH=/opt/render/.cache/ms-playwright
mkdir -p /opt/render/.cache/ms-playwright

# 依存関係インストール
pip install --upgrade pip setuptools wheel
pip install -r requirements.txt

# Playwrightブラウザ
playwright install --with-deps chromium

echo "✅ ビルド完了"
