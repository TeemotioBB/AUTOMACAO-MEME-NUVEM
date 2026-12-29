import contextlib
import hashlib
import io
import os
import sqlite3
import unittest
from unittest.mock import Mock, patch

from main import run
from services import Phone, media_error

NAME='meme_b180403edc7ac960.mp4'
DIGEST=hashlib.md5(b'teste').hexdigest()
PATH='/storage/emulated/0/Download/'+NAME
ROW='Row: 0 _id=84, _display_name='+NAME
URI='content://media/external/video/media/84'
PRIMARY=URI.replace('external/','external_primary/')
DENIED=('Error while accessing provider:media\njava.lang.SecurityException: '
        'Permission Denial: android.permission.READ_MEDIA_VIDEO private@example.org')
EMPTY='No result found.'


def scan(uri):
    return 'Result: Bundle[{android.intent.extra.STREAM='+uri+'}]'


class MediaStoreTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch('services.time.sleep'))
        self.p=Phone.__new__(Phone)
        self.p.shell=Mock()

    def test_reuse_scans_before_query(self):
        self.enterContext(patch.dict(os.environ,PERFIL='teste',REUSAR_MP4=NAME,
                                     CAPA='NAO',LEGENDAS='DESCRICAO'))
        db=sqlite3.connect(':memory:',isolation_level=None)
        self.addCleanup(db.close)
        drive=Mock()
        drive.videos.return_value=[dict(name='exemplo.mp4',id='1',md5Checksum=DIGEST)]
        self.p.session=contextlib.nullcontext
        self.p.stage=Mock()
        self.p.shell.side_effect=[DIGEST+'  /sdcard/Download/'+NAME,PATH,
                                  scan(PRIMARY),DIGEST+'  -']
        with patch('main.Instagram') as app:
            run(db,drive,self.p,'galeria','2026-12-28')
        self.p.stage.assert_not_called()
        drive.download.assert_not_called()
        drive.archive.assert_not_called()
        app.assert_not_called()
        self.assertIn('content read --uri '+PRIMARY,self.p.shell.call_args.args[0])
        self.assertIn('--method scan_file',self.p.shell.call_args_list[2].args[0])
        self.assertEqual(self.p.shell.call_count,4)
        self.assertIsNone(db.execute('SELECT 1 FROM fila').fetchone())

    def test_new_upload_when_query_fails_and_scan_returns_uri(self):
        self.p.shell.side_effect=[PATH,DENIED,scan(PRIMARY),DIGEST+'  -']
        self.assertEqual(self.p.gallery(NAME,DIGEST),PRIMARY)

    def test_already_indexed(self):
        self.p.shell.side_effect=[PATH,ROW,DIGEST+'  -']
        self.assertEqual(self.p.gallery(NAME,DIGEST),URI)
        self.assertIn(f"""--where "_display_name='{NAME}'" """,self.p.shell.call_args_list[1].args[0])
        self.assertEqual(self.p.shell.call_count,3)

    def test_verified_typed_uri_for_generic_scan(self):
        self.p.shell.side_effect=[PATH,EMPTY,scan('content://media/external/file/84'),DIGEST+'  -']
        self.assertEqual(self.p.gallery(NAME,DIGEST),URI)
        self.assertIn('content read --uri '+URI,self.p.shell.call_args.args[0])

    def test_primary_after_broadcast(self):
        self.p.shell.side_effect=[PATH,EMPTY,'Result: Bundle[{android.intent.extra.STREAM=null}]',
                                  'Broadcast completed: result=0',EMPTY,ROW,DIGEST+'  -']
        self.assertEqual(self.p.gallery(NAME,DIGEST),PRIMARY)

    def test_duplicate(self):
        self.p.shell.side_effect=[PATH,ROW+'\n'+ROW.replace('84','85',1)]
        with self.assertRaisesRegex(RuntimeError,'Mais de um registro'):
            self.p.gallery(NAME,DIGEST)

    def test_wrong_content_aborts(self):
        self.p.shell.side_effect=[PATH,EMPTY,scan(URI),'a'*32+'  -']
        with self.assertRaisesRegex(RuntimeError,'difere'):
            self.p.gallery(NAME,DIGEST)

    def test_denied_reports_reason_without_raw_output(self):
        self.p.shell.side_effect=lambda cmd: PATH if cmd.startswith('readlink') else DENIED
        log=io.StringIO()
        with contextlib.redirect_stdout(log),self.assertRaisesRegex(RuntimeError,'permissão negada') as err:
            self.p.gallery(NAME,DIGEST)
        self.assertIn('READ_MEDIA_VIDEO',log.getvalue())
        self.assertNotIn('private@example.org',log.getvalue()+str(err.exception))

    def test_invalid_scan_result_is_never_sent_to_shell(self):
        self.p.shell.side_effect=lambda cmd: (PATH if cmd.startswith('readlink') else
            scan(URI+';echo BAD') if 'content call' in cmd else EMPTY)
        with self.assertRaisesRegex(RuntimeError,'sem registro'):
            self.p.gallery(NAME,DIGEST)
        for c in self.p.shell.call_args_list:
            self.assertNotIn('BAD',c.args[0])
            self.assertNotIn('content read',c.args[0])

    def test_photo_for_current_path(self):
        name=NAME.replace('.mp4','.png')
        path='/storage/emulated/10/Download/'+name
        self.p.shell.side_effect=[path,ROW.replace(NAME,name),DIGEST+'  -']
        self.assertEqual(self.p.gallery(name,DIGEST),URI.replace('/video/','/images/'))
        self.assertIn('--user 10',self.p.shell.call_args.args[0])

    def test_diagnostic_categories(self):
        self.assertIsNone(media_error(EMPTY))
        self.assertIn('coluna',media_error('java.lang.IllegalArgumentException: Invalid column _data'))
        self.assertIn('provedor',media_error('Could not find provider: media'))
        self.assertIn('IllegalStateException',media_error('java.lang.IllegalStateException: failed'))

    def test_reuse_mismatch_no_scan(self):
        self.p.shell.return_value='a'*32+'  -'
        with self.assertRaisesRegex(RuntimeError,'Nenhum reenvio'):
            self.p.reuse(NAME,DIGEST)
        self.assertEqual(self.p.shell.call_count,1)

    def test_empty_read_never_confirms(self):
        def simulate(cmd):
            if 'content read' in cmd: return hashlib.md5(b'').hexdigest()+'  -'
            if 'content query' in cmd: return ROW
            if 'readlink' in cmd: return PATH
            return EMPTY
        self.p.shell.side_effect=simulate
        with self.assertRaisesRegex(RuntimeError,'leitura vazia'):
            self.p.gallery(NAME,DIGEST)

    def test_clean_stops_on_similar_name(self):
        self.p.path='/sdcard/Download/'+NAME
        self.p.shell.side_effect=[DIGEST+'  '+self.p.path,ROW+'.bak']
        with self.assertRaisesRegex(RuntimeError,'Galeria mudou'):
            self.p.clean(PRIMARY,DIGEST)
        self.assertEqual(self.p.shell.call_count,2)
