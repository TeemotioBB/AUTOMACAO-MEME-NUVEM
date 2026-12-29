import os, re, secrets
from services import check,env

def slot(now):
    value=os.getenv('HORARIOS','19:00')
    times=[x.strip() for x in value.split(',')]
    check(all(re.fullmatch(r'(?:[01]\d|2[0-3]):[0-5]\d',t) for t in times),'Confira HORARIOS')
    minutes=sorted(int(t[:2])*60+int(t[-2:]) for t in times)
    check(all(b-a>=15 for a,b in zip(minutes,minutes[1:]+[minutes[0]+1440])),'Separe horários por 15 minutos')
    for t in times:
        if 0<=now.hour*60+now.minute-int(t[:2])*60-int(t[-2:])<15:
            return now.date().isoformat()+('' if t=='19:00' else 'T'+t)
    return None

def assets(d,f,marker):
    caption=f.get('description','').strip()
    bank=os.getenv('LEGENDAS','DESCRICAO')
    check(bank in ('ARQUIVO','DESCRICAO'),'Confira LEGENDAS')
    if not caption and bank=='ARQUIVO':
        item=d.item('Legendas.txt')
        check(int(item['size'])<=65536,'Reduza Legendas.txt a 64 KiB')
        lines=[s.strip() for s in d.download(item).decode('utf-8-sig').splitlines() if s.strip()]
        check(lines,'Legendas.txt vazio')
        caption=secrets.choice(lines)
    text=' '.join(' '.join([caption,os.getenv('HASHTAGS',''),marker]).split())
    check(len(text)<=300 and text.isprintable() or (len(text)<=300 and text.replace('\u200d','').isprintable()),'Confira caracteres e limite de 300 na legenda')
    cover=None
    if os.getenv('CAPA','NAO')=='SIM':
        item=d.item('Capa.png')
        check(int(item['size'])<=8*1024**2,'Reduza a capa a 8 MiB')
        cover=d.download(item)
        check(cover.startswith(b'\x89PNG\r\n\x1a\n'),'Capa.png precisa ser PNG')
    return text,cover
