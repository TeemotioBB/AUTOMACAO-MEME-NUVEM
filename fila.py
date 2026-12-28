import sys,sqlite3
db=sqlite3.connect('file:/data/fila.db?mode=rw',uri=True)
if len(sys.argv)==3 and sys.argv[1] in ['publicado','nao-publicado']:
    ref=sys.argv[2]
    where=" WHERE ref=? AND estado IN ('preparando','incerto')"
    with db:
        cmd="UPDATE fila SET estado='conferido'" if sys.argv[1]=='publicado' else 'DELETE FROM fila'
        print('Registros alterados',db.execute(cmd+where,(ref,)).rowcount)
for row in db.execute('SELECT dia,ref,estado FROM fila ORDER BY dia DESC LIMIT 30'): print(*row)
