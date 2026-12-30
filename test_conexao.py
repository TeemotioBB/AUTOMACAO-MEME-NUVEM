import contextlib
import io
import os
import sqlite3
import unittest
from unittest.mock import Mock, call, patch

from main import run
from instagram import Instagram
from services import Phone, is_video_document, media_error
from test_mediastore import DIGEST, NAME, PATH, PRIMARY, ROW, DENIED, scan

DEAD='Error while accessing provider:media\nandroid.os.DeadObjectException\n    at android.os.BinderProxy.transactNative(Native Method)'
NULL='Result: Bundle[{android.intent.extra.STREAM=null}]'
DOC='content://com.android.externalstorage.documents/document/primary%3ADownload%2F'+NAME
SUM=DIGEST+'  -'


class ConnectionTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.dict(os.environ, MODO='galeria', LIMPAR='NAO', CAPA='NAO',
                                    REUSAR_MP4=NAME, PERFIL='teste', LEGENDAS='DESCRICAO'))
        self.sleep=self.enterContext(patch('services.time.sleep'))
        self.output=self.enterContext(contextlib.redirect_stdout(io.StringIO()))
        self.p=Phone.__new__(Phone)
        self.p.shell=Mock()
        self.drive=Mock()
        self.drive.videos.return_value=[dict(name='teste.mp4', id='exemplo', md5Checksum=DIGEST)]
        self.db=sqlite3.connect(':memory:',isolation_level=None)
        self.addCleanup(self.db.close)
        self.app=self.enterContext(patch('main.Instagram'))

    def simulate_session(self,doc_result):
        self.p.call=Mock(return_value={'envStatus':2})
        self.p.stage=Mock()
        def shell(cmd):
            if cmd=='getprop sys.boot_completed': return '1'
            if cmd.startswith('md5sum '): return DIGEST+'  /sdcard/Download/'+NAME
            if cmd.startswith('readlink '): return PATH
            if '--method scan_file' in cmd: return NULL
            if 'content query' in cmd: return DEAD
            if 'content read --uri '+DOC+' --user 0 | md5sum' in cmd: return doc_result
            self.fail('Comando inesperado '+cmd)
        self.p.shell.side_effect=shell
        run(self.db,self.drive,self.p,os.environ['MODO'],'2026-12-28')

    def assert_stopped(self):
        self.assertEqual(self.p.call.call_args_list,[call('info'),call('powerOn'),call('powerOff'),call('info')])
        self.p.stage.assert_not_called()
        self.drive.download.assert_not_called()
        self.drive.archive.assert_not_called()
        self.assertIsNone(self.db.execute('SELECT 1 FROM fila').fetchone())
        self.assertIn('Desligamento confirmado',self.output.getvalue())
        self.assertNotIn('Galeria confirmada',self.output.getvalue())

    def test_log_with_document_available(self):
        self.simulate_session(SUM)
        self.assert_stopped()
        self.app.assert_not_called()
        queries=[c.args[0] for c in self.p.shell.call_args_list if 'content query' in c.args[0]]
        self.assertEqual(len(queries),2)
        self.assertIn('external_primary/video/media',queries[1])
        self.assertIn('Acesso por Documentos confirmado',self.output.getvalue())
        self.assertIn('resultado nulo',self.output.getvalue())
        self.assertEqual(self.sleep.call_args_list,[call(4),call(3),call(2)])

    def test_log_with_document_denied(self):
        with self.assertRaisesRegex(RuntimeError,'DeadObjectException.*permissão negada'):
            self.simulate_session(DENIED)
        self.assert_stopped()
        self.app.assert_not_called()
        self.assertNotIn('private@example.org',self.output.getvalue())

    def test_repeated_death_even_for_document(self):
        with self.assertRaisesRegex(RuntimeError,'DeadObjectException'):
            self.simulate_session(DEAD)
        self.assert_stopped()
        self.app.assert_not_called()
        self.assertEqual(self.p.shell.call_count,7)

    def test_wrong_document_never_starts_preview(self):
        os.environ['MODO']='previa'
        with self.assertRaisesRegex(RuntimeError,'difere'):
            self.simulate_session('a'*32+'  -')
        self.assert_stopped()
        self.app.assert_not_called()

    def test_document_preview_stops_before_share(self):
        os.environ['MODO']='previa'
        self.simulate_session(SUM)
        self.assert_stopped()
        app=self.app.return_value
        self.assertEqual(app.prepare.call_args.args[0],DOC)
        app.tap.assert_not_called()
        app.confirm.assert_not_called()

    def test_disconnect_recovers_through_native_media(self):
        self.p.shell.side_effect=[PATH,NULL,DEAD,ROW,SUM]
        self.assertEqual(self.p.gallery(NAME,DIGEST,scan_first=True),PRIMARY)
        self.sleep.assert_called_once_with(3)
        self.assertFalse(any('documents/' in c.args[0] for c in self.p.shell.call_args_list))

    def test_single_recovery_on_new_upload(self):
        self.p.shell.side_effect=[PATH,DEAD,scan(PRIMARY),SUM]
        self.assertEqual(self.p.gallery(NAME,DIGEST),PRIMARY)
        self.sleep.assert_called_once_with(3)

    def test_reopens_exact_uri_when_read_is_interrupted(self):
        self.p.shell.side_effect=[PATH,scan(PRIMARY),DEAD,SUM]
        self.assertEqual(self.p.gallery(NAME,DIGEST,scan_first=True),PRIMARY)
        self.assertEqual(self.p.shell.call_args_list[-1],self.p.shell.call_args_list[-2])
        self.assertIn('content read --uri '+PRIMARY,self.p.shell.call_args.args[0])
        self.sleep.assert_called_once_with(3)

    def test_error_during_scan_does_not_repeat_scan(self):
        self.p.shell.side_effect=[PATH,DEAD,ROW,SUM]
        self.assertEqual(self.p.gallery(NAME,DIGEST,scan_first=True),PRIMARY)
        self.assertEqual(sum('scan_file' in c.args[0] for c in self.p.shell.call_args_list),1)

    def test_no_document_for_publish_cleanup_or_cover(self):
        for key,value in [('MODO','publicar'),('CAPA','SIM'),('LIMPAR','SIM')]:
            with self.subTest(key=key),patch.dict(os.environ,{key:value}):
                self.p.shell.side_effect=[PATH,NULL,DEAD,DEAD]
                with self.assertRaisesRegex(RuntimeError,'DeadObjectException'):
                    self.p.gallery(NAME,DIGEST,scan_first=True)
                self.assertFalse(any('documents/' in c.args[0] for c in self.p.shell.call_args_list))

    def test_no_publishing_if_unexpected_document_returned(self):
        os.environ.update(MODO='publicar',AUTORIZAR='PUBLICAR @teste')
        self.p.session=contextlib.nullcontext
        self.p.stage=Mock()
        self.p.transfer=Mock(return_value=DOC)
        with self.assertRaisesRegex(RuntimeError,'apenas em testes'):
            run(self.db,self.drive,self.p,'publicar','2026-12-28')
        self.app.assert_not_called()
        self.drive.archive.assert_not_called()

    def test_suffix_is_not_passed_to_shell(self):
        self.p.shell.side_effect=[PATH,scan(PRIMARY+'?includePending=1&x=example'),SUM]
        self.assertEqual(self.p.gallery(NAME,DIGEST,scan_first=True),PRIMARY)
        self.assertNotIn('includePending',self.p.shell.call_args.args[0])

    def test_document_uri_whitelist_and_grant(self):
        self.assertTrue(is_video_document(DOC))
        for bad in [DOC+';echo bad',DOC+'?token',DOC.replace('Download','DCIM'),DOC.replace('mp4','png')]:
            self.assertFalse(is_video_document(bad))
        app=Instagram(self.p,'teste')
        app.profile=Mock()
        with self.assertRaisesRegex(RuntimeError,'só em prévia'):
            app.prepare(DOC,'abc')
        app.profile.assert_not_called()
        os.environ['MODO']='previa'
        self.p.shell.return_value='Error: Permission Denial'
        with self.assertRaisesRegex(RuntimeError,'recusou'):
            app.prepare(DOC,'abc')
        self.assertEqual(self.p.shell.call_count,2)
        self.assertIn('cmd package query-activities',self.p.shell.call_args_list[0].args[0])
        self.assertIn(DOC+' --grant-read-uri-permission',self.p.shell.call_args.args[0])

    def test_dead_object_is_specific(self):
        self.assertEqual(media_error('java.lang.RuntimeException: '+DEAD),'DeadObjectException')
