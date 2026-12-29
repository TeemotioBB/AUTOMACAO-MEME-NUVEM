import base64
import contextlib
import gzip
import io
import os
import random
import sqlite3
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, call, patch

from instagram import Instagram, ScreenError, parse_screen, unpack_block
from main import run
from services import Phone
from test_conexao import DOC, SUM
from test_mediastore import NAME, DIGEST, PATH


def node(text,resource='',klass='view',bounds='[1,2][5,8]'):
    return (f'<node package="com.instagram.android" text="{text}" resource-id="{resource}" '
            f'class="{klass}" enabled="true" bounds="{bounds}"/>')

def xml(*items):
    return ('<?xml version="1.0" encoding="UTF-8"?><hierarchy rotation="0">'+
            ''.join(items)+'</hierarchy>').encode()

def frame(data):
    data=gzip.compress(data)
    return f'MPUI:G:{len(data)}:0:\n'+base64.encodebytes(data).decode()+':MPEND'


class ScreenTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch('instagram.time.sleep'))
        self.log=self.enterContext(contextlib.redirect_stdout(io.StringIO()))
        self.phone=Mock()
        self.app=Instagram(self.phone,'teste')

    def test_noise_and_unicode(self):
        data=b'warn\n'+xml(node('Café &amp; chá 🐱'))+b'\nUI hierarchy dumped'
        self.phone.shell.return_value='warn\n'+frame(data)+'\nextra'
        self.assertEqual(self.app.screen()[0].get('text'),'Café & chá 🐱')
        self.phone.shell.assert_called_once()

    def test_reject_ambiguous_or_damaged_screen(self):
        good=xml(node('Perfil'))
        for data in [good+good,good[:-5],xml('<node>'),xml(node('A\x01')),b'<!DOCTYPE x>'+good,
                     xml('<node package="outro"/>'),b'no XML']:
            with self.subTest(data=data[:12]),self.assertRaises(ScreenError):
                parse_screen('X',data)
        with self.assertRaises(ScreenError):
            parse_screen('G',gzip.compress(good)[:-4])

    def test_corrupt_transport(self):
        for message in ['', 'MPUI:G:12:0:123','MPUI:G:1:0:%:MPEND',
                        'MPUI:X:1:1:YQ==:MPEND','MPERR:IDLE','MPERR:ROOT','MPERR:PERMISSION']:
            with self.subTest(message=message),self.assertRaises(ScreenError):
                unpack_block(message,0)

    def test_invalid_xml_on_both_attempts_never_taps_or_discloses_text(self):
        self.phone.shell.return_value=frame(xml('<node text="CONTEUDO_PRIVADO">'))
        with self.assertRaisesRegex(RuntimeError,'abertura do Instagram.*XML inválido') as err:
            self.app.profile()
        commands=[c.args[0] for c in self.phone.shell.call_args_list]
        self.assertEqual(sum('uiautomator dump' in c for c in commands),2)
        self.assertFalse(any('input tap' in c or 'am start' in c for c in commands))
        self.assertNotIn('CONTEUDO_PRIVADO',self.log.getvalue()+str(err.exception))
        self.assertIn('tentativa 2/2',self.log.getvalue())
        self.assertTrue(commands[-1].startswith('rm -f /data/local/tmp/meme_'))

    def test_partial_response_rereads_without_tapping_twice(self):
        nav=frame(xml(node('Perfil')))
        profile=frame(xml(node('teste','action_bar_title'),node('Editar perfil')))
        self.phone.shell.side_effect=['',nav,'',profile[:-15],profile,'']
        self.app.profile()
        self.assertEqual(sum('input tap' in c.args[0] for c in self.phone.shell.call_args_list),1)
        self.assertIn('perfil | tentativa 1/2 | resposta da captura cortada',self.log.getvalue())

    def test_real_shell_compression_chunking_and_cleanup(self):
        # Simula exeCommand limitando a resposta a 1024 caracteres.
        folder=Path(self.enterContext(tempfile.TemporaryDirectory()))
        rng=random.Random(42)
        data=xml(node('Perfil'),node(rng.randbytes(5000).hex()))
        source=folder/'source'
        source.write_bytes(data)
        def shell(command):
            command=command.replace('/data/local/tmp/',str(folder)+'/')
            script='uiautomator() { for arg in "$@"; do out="$arg"; done; cat "$FIXTURE" > "$out"; }\n'
            return subprocess.check_output(['/bin/sh','-c',script+command],text=True,timeout=5,
                                           env=dict(os.environ,FIXTURE=str(source)))[:1024].strip()
        self.phone.shell.side_effect=shell
        self.assertEqual(self.app.screen()[0].get('text'),'Perfil')
        commands=[c.args[0] for c in self.phone.shell.call_args_list]
        self.assertTrue(any('dd if=' in cmd for cmd in commands))
        self.assertEqual(list(folder.iterdir()),[source])
        self.assertIn('cortada',self.log.getvalue())


class PreviewTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.dict(os.environ,MODO='previa',PERFIL='teste',CAPA='NAO',LIMPAR='NAO',
                                     LEGENDAS='DESCRICAO',HASHTAGS='',DOCUMENTOS_DIRETO='SIM',
                                     REUSAR_MP4=NAME,AUTORIZAR='NAO'))
        self.enterContext(patch('services.time.sleep'))
        self.enterContext(patch('main.secrets.token_hex',return_value='37338ba501abcd12'))
        self.log=self.enterContext(contextlib.redirect_stdout(io.StringIO()))
        self.db=sqlite3.connect(':memory:',isolation_level=None)
        self.addCleanup(self.db.close)
        self.drive=Mock()
        self.drive.videos.return_value=[dict(name='teste.mp4',id='1',md5Checksum=DIGEST)]
        self.phone=Phone.__new__(Phone)
        self.phone.call=Mock(return_value={'envStatus':2})
        self.phone.stage=Mock()
        self.phone.shell=Mock(side_effect=self.device)
        self.frames=[]
        self.result=SUM

    def device(self,cmd):
        if cmd=='getprop sys.boot_completed': return '1'
        if cmd.startswith('md5sum '): return DIGEST+'  /sdcard/Download/'+NAME
        if cmd.startswith('readlink '): return PATH
        if 'content read --uri '+DOC in cmd: return self.result
        if cmd.startswith('cmd package query-activities '): return 'No activities found'
        if 'uiautomator dump' in cmd: return self.frames.pop(0)
        if cmd.startswith(('monkey ','rm -f /data/local/tmp/meme_')): return ''
        if cmd.startswith('am start ') and DOC in cmd: return 'Starting: Intent'
        if cmd=='input tap 3 5': return ''
        self.fail('Comando inesperado '+cmd)

    def check_stop(self):
        self.assertEqual(self.phone.call.call_args_list,[call('info'),call('powerOn'),call('powerOff'),call('info')])
        self.phone.stage.assert_not_called()
        self.drive.download.assert_not_called()
        self.drive.archive.assert_not_called()
        self.assertIsNone(self.db.execute('SELECT 1 FROM fila').fetchone())
        self.assertIn('Desligamento confirmado',self.log.getvalue())

    def test_direct_preview_with_truncated_editor(self):
        caption=node('M37338ba501','caption','android.widget.EditText')
        share=node('Compartilhar',bounds='[80,90][100,110]')
        editor=frame(xml(node('Novo reel'),caption,share))
        self.frames=[frame(xml(node('Perfil'))),frame(xml(node('teste','action_bar_title'),
                     node('Editar perfil'))),editor[:50],editor,frame(xml(caption,share))]
        run(self.db,self.drive,self.phone,'previa','2026-12-28')
        self.assertIn('Tela | editor do Reel',self.log.getvalue())
        self.assertIn('Prévia validada',self.log.getvalue())
        self.assertFalse(self.frames)
        self.assertEqual(sum(c.args[0].startswith('am start') for c in self.phone.shell.call_args_list),1)
        self.check_stop()

    def test_no_ui_after_document_mismatch(self):
        self.result='a'*32+'  -'
        with self.assertRaisesRegex(RuntimeError,'difere'):
            run(self.db,self.drive,self.phone,'previa','2026-12-28')
        self.check_stop()

    def test_persistent_empty_response_stops_before_any_tap(self):
        self.frames=['','MPERR:ROOT']
        with self.assertRaisesRegex(RuntimeError,'abertura do Instagram.*sem raiz'):
            run(self.db,self.drive,self.phone,'previa','2026-12-28')
        self.assertFalse(any(c.args[0].startswith(('input tap','am start')) for c in self.phone.shell.call_args_list))
        self.check_stop()

    def test_direct_mode_needs_reuse_and_no_cleanup(self):
        for options in ({'REUSAR_MP4':''},{'LIMPAR':'SIM'}):
            with patch.dict(os.environ,options),self.assertRaisesRegex(RuntimeError,'DOCUMENTOS_DIRETO'):
                run(self.db,self.drive,self.phone,'previa','2026-12-28')
        self.phone.call.assert_not_called()
        self.drive.download.assert_not_called()

    def test_direct_mode_rejects_publication(self):
        with patch.dict(os.environ,AUTORIZAR='PUBLICAR @teste',MODO='publicar'):
            with self.assertRaisesRegex(RuntimeError,'DOCUMENTOS_DIRETO'):
                run(self.db,self.drive,self.phone,'publicar','2026-12-28')
        self.phone.call.assert_not_called()
        self.assertIsNone(self.db.execute('SELECT 1 FROM fila').fetchone())
