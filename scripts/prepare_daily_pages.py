"""Update the Pages snapshot only when public content has changed."""
import argparse
import json
import shutil
import tempfile
from pathlib import Path

PUBLIC_PATHS = ('index.html', 'assets', 'api', 'dados-publicos.json')
VOLATILE = {'geradoEm', 'geradoTs', 'cacheBust', 'atualizadoEm'}
BOOTSTRAP_FIELDS = (
    'id nome loteria status dataSorteio data_sorteio inicioPagamento '
    'inicio_pagamento fimPagamento fim_pagamento inicioPalpite inicio_palpite '
    'fimPalpite fim_palpite valorCota valor_cota totalCotas total_cotas cotasTotal '
    'cotasAdquiridas cotas_adquiridas cotasDisponiveis cotas_disponiveis '
    'premiacao premioPorCota premio_por_cota faixaNumeros faixa_numeros '
    'qtdMin qtd_min qtdMax qtd_max qtdPalpite qtd_palpite numerosSorteados '
    'numeros_sorteados'
).split()


def copy_path(source, target):
    if source.is_symlink():
        raise ValueError('Symlinks are not supported in the public snapshot')
    if source.is_dir():
        if any(p.is_symlink() for p in source.rglob('*')):
            raise ValueError('Symlinks are not supported in the public snapshot')
        shutil.copytree(source, target)
    else:
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, target)


def public_files(root):
    result = {}
    for name in PUBLIC_PATHS:
        path = root / name
        files = sorted(path.rglob('*')) if path.is_dir() else [path]
        for file in files:
            if not file.is_file():
                continue
            rel = file.relative_to(root).as_posix()
            content = file.read_bytes()
            if rel in ('dados-publicos.json', 'api/bootstrap.json'):
                data = json.loads(content)
                if not isinstance(data, dict):
                    raise ValueError('Expected a JSON object')
                data = {k: v for k, v in data.items() if k not in VOLATILE}
                content = json.dumps(data, sort_keys=True, ensure_ascii=False).encode()
            result[rel] = content
    return result


def prepare(source, published):
    if source.resolve() == published.resolve():
        raise ValueError('Source and publication must differ')
    data = json.loads((source / 'dados-publicos.json').read_text(encoding='utf-8'))
    if not isinstance(data, dict) or data.get('ok') is False:
        raise ValueError('Invalid public data; keeping the previous site')
    if not isinstance(data.get('boloes'), list):
        raise ValueError('Missing public pools list')
    html = (source / 'index.html').read_text(encoding='utf-8')
    if '<html' not in html.lower() or '</html>' not in html.lower():
        raise ValueError('Invalid HTML; keeping the previous site')
    with tempfile.TemporaryDirectory() as tmp:
        candidate = Path(tmp)
        for name in PUBLIC_PATHS:
            if (source / name).exists():
                copy_path(source / name, candidate / name)
        bootstrap = {
            'ok': bool(data.get('ok', True)),
            'geradoEm': data.get('geradoEm'),
            'geradoTs': data.get('geradoTs'),
            'versao': data.get('versao'),
            'boloes': [{k: b[k] for k in BOOTSTRAP_FIELDS if k in b}
                       for b in data['boloes'] if isinstance(b, dict)],
        }
        (candidate / 'api').mkdir(exist_ok=True)
        (candidate / 'api/bootstrap.json').write_text(
            json.dumps(bootstrap, ensure_ascii=False, separators=(',', ':')) + '\n',
            encoding='utf-8')
        if public_files(candidate) == public_files(published):
            return False
        for name in PUBLIC_PATHS:
            target = published / name
            if target.is_dir():
                shutil.rmtree(target)
            elif target.exists():
                target.unlink()
            if (candidate / name).exists():
                copy_path(candidate / name, target)
    return True


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('source', type=Path)
    parser.add_argument('published', type=Path)
    args = parser.parse_args()
    print('changed=' + str(prepare(args.source, args.published)).lower())
