"""PyInstaller 打包入口：python run_qinglu.py 等价于 python -m qinglu。"""
from qinglu.app import main

if __name__ == "__main__":
    raise SystemExit(main())
