"""导出可分享的应用源码包，排除环境、密钥与运行数据。"""
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED
from base.config import ROOT

EXCLUDED = {'.git', '.venv', '__pycache__', '.pytest_cache', 'runtime', 'models', 'volumes'}

def source_files():
    for path in ROOT.rglob('*'):
        relative = path.relative_to(ROOT)
        if any(part in EXCLUDED for part in relative.parts):
            continue
        if path.is_file() and path.name != '.env' and path.suffix not in ('.pyc', '.log', '.db'):
            yield path, relative

if __name__ == '__main__':
    target = ROOT / 'runtime' / 'apparel-rag-source.zip'
    target.parent.mkdir(exist_ok=True)
    count = 0
    with ZipFile(target, 'w', ZIP_DEFLATED) as archive:
        for path, relative in source_files():
            archive.write(path, Path('apparel-rag') / relative)
            count += 1
    print(f'Packaged {count} files: {target.name}')
