import ast, os, sys

errors = []
ok = 0
for root, dirs, files in os.walk('.'):
    dirs[:] = [d for d in dirs if not d.startswith('.') and d != '__pycache__']
    for f in files:
        if not f.endswith('.py'):
            continue
        path = os.path.join(root, f)
        try:
            src = open(path, encoding='utf-8').read()
            ast.parse(src)
            ok += 1
        except SyntaxError as e:
            errors.append(f'SYNTAX ERROR: {path}:{e.lineno}: {e.msg}')
        except Exception as e:
            errors.append(f'READ ERROR: {path}: {e}')

print(f'Parsed {ok} files OK')
if errors:
    for e in errors:
        print(e)
    sys.exit(1)
else:
    print('All files are syntactically valid.')
