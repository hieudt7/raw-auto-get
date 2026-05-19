#!/bin/bash
cd "$(dirname "$0")"
pip3 install -r requirements.txt --break-system-packages -q
python3 app.py
