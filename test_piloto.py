import unittest,sqlite3,os,contextlib,hashlib
from unittest.mock import Mock,call,patch
from main import reserve,run
from services import Phone,Drive
from instagram import Instagram
import xml.etree.ElementTree as ET

class Tests(unittest.TestCase):
    def setUp(self):
        p=patch.dict(os.environ,dict(AUTORIZAR='PUBLICAR @teste',PERFIL='teste',LIMPAR='SIM'))
        p.start(); self.addCleanup(p.stop)
        self.db=sqlite3.connect(':memory:',isolation_level=None)
        self.addCleanup(self.db.close)
        self.d,self.p=Mock(),Mock()
        self.p.session.side_effect=contextlib.nullcontext
        self.f=dict(name='teste.mp4',id='123',md5Checksum='abc',version='1')
        self.d.videos.return_value=[self.f]
        m=patch('main.Instagram'); self.app=m.start().return_value; self.addCleanup(m.stop)
    def go(self,mode='publicar',day='2026-12-28'):
        run(self.db,self.d,self.p,mode,day)
    def test_initial(self):
        self.go('diagnostico'); self.p.session.assert_not_called()
    def test_gallery(self):
        self.go('galeria'); self.app.prepare.assert_not_called(); self.d.archive.assert_not_called()
    def phone_for_upload(self):
        self.p=Phone.__new__(Phone)
        self.p.call=Mock()
        self.p.transfer=Mock()
        self.d.download.return_value=b'video'
        env=patch.dict(os.environ,MODO='galeria',CAPA='NAO',TESTE_ID='galeria-01')
        env.start(); self.addCleanup(env.stop)
        sleep=patch('services.time.sleep')
        sleep.start(); self.addCleanup(sleep.stop)
        put=patch('services.urlopen')
        request=put.start(); self.addCleanup(put.stop)
        request.return_value.__enter__.return_value.status=200
        return request
    def test_upload_after_boot_with_cover(self):
        put=self.phone_for_upload()
        os.environ['CAPA']='SIM'
        self.d.item.return_value={'size':'8'}
        self.d.download.side_effect=[b'\x89PNG\r\n\x1a\n',b'video']
        off={'envStatus':2}
        url={'presignedUrl':'https://example.invalid/file'}
        self.p.call.side_effect=[off,None,'0','1',url,url,None,off]
        with patch('main.secrets.token_hex',return_value='0'*16):
            self.go('galeria')
        boot=call('exeCommand',command='getprop sys.boot_completed')
        self.assertEqual(self.p.call.call_args_list,[
            call('info'),call('powerOn'),boot,boot,
            call('uploadUrl',fileName='meme_0000000000000000.mp4'),
            call('uploadUrl',fileName='meme_0000000000000000.png'),
            call('powerOff'),call('info')])
        self.assertEqual([c.args[0].data for c in put.call_args_list],[b'video',b'\x89PNG\r\n\x1a\n'])
        self.assertEqual(self.p.transfer.call_count,2)
    def test_upload_error_stops_and_keeps_test_reserved(self):
        put=self.phone_for_upload()
        off={'envStatus':2}
        self.p.call.side_effect=[off,None,'1',RuntimeError('uploadUrl código 33301'),None,off]
        self.assertTrue(reserve(self.db,'galeria'))
        with self.assertRaisesRegex(RuntimeError,'33301'):
            self.go('galeria')
        self.assertEqual(self.p.call.call_args_list[-2:],[call('powerOff'),call('info')])
        put.assert_not_called()
        self.p.transfer.assert_not_called()
        self.app.prepare.assert_not_called()
        self.d.archive.assert_not_called()
        self.assertFalse(reserve(self.db,'galeria'))
        self.assertIsNone(self.db.execute('SELECT 1 FROM fila').fetchone())
    def test_boot_timeout_skips_upload(self):
        put=self.phone_for_upload()
        off={'envStatus':2}
        self.p.call.side_effect=[off,None]+['0']*20+[None,off]
        with self.assertRaisesRegex(RuntimeError,'Android indisponível'):
            self.go('galeria')
        self.assertNotIn('uploadUrl',[c.args[0] for c in self.p.call.call_args_list])
        self.assertEqual(self.p.call.call_args_list[-2:],[call('powerOff'),call('info')])
        put.assert_not_called()
    def test_preview(self):
        self.go('previa'); self.app.tap.assert_not_called(); self.p.clean.assert_not_called()
    def test_publish(self):
        self.go(); self.go()
        self.d.archive.assert_called_once_with(self.f)
        self.p.clean.assert_called_once(); self.app.tap.assert_called_once()
    def test_copy(self):
        self.go(); self.f['id']='copy'; self.go(day='2026-12-29')
        self.app.tap.assert_called_once()
    def test_uncertain(self):
        self.app.confirm.side_effect=RuntimeError
        with self.assertRaises(RuntimeError): self.go()
        self.go(day='2026-12-29')
        self.app.tap.assert_called_once(); self.d.archive.assert_not_called(); self.p.clean.assert_not_called()
    def test_auth(self):
        os.environ['AUTORIZAR']=''
        with self.assertRaises(RuntimeError): self.go()
        self.p.session.assert_not_called()
    def test_empty(self):
        self.d.videos.return_value=[]; self.go(); self.p.session.assert_not_called()
    def test_no_cleanup(self):
        os.environ['LIMPAR']='NAO'; self.go(); self.p.clean.assert_not_called()
    def test_modified(self):
        d=Drive.__new__(Drive); d.token='a'; d.folder='x'
        with patch('services.api',return_value=dict(parents=['x'],version='2',trashed=False)) as a:
            with self.assertRaises(RuntimeError): d.archive(self.f)
            a.assert_called_once()
    def test_off(self):
        p=Phone.__new__(Phone); p.call=Mock(return_value={'envStatus':2}); p.shell=Mock(return_value='1')
        with patch('services.time.sleep'),self.assertRaises(RuntimeError),p.session(): raise RuntimeError()
        p.call.assert_called_with('powerOff')
    def test_busy(self):
        p=Phone.__new__(Phone); p.call=Mock(return_value={'envStatus':4})
        with self.assertRaises(RuntimeError),p.session(): pass
        p.call.assert_called_once_with('info')
    def test_ui(self):
        app=Instagram(self.p,'teste')
        def n(t='',id='',cls='view'):
            return ET.Element('node',{'enabled':'true','text':t,'class':cls,'resource-id':id,'bounds':'[1,2][5,8]','clickable':'true'})
        profile=[n('teste','action_bar_title'),n('Editar perfil'),n('Reels')]
        cap=[n('M123','caption','android.widget.EditText'),n('Compartilhar')]
        app.screen=Mock(side_effect=[[n('Perfil')],profile,[n('Reel'),n('Stories')],[n('Legenda','caption','android.widget.EditText')],cap,[n('Perfil')],profile,[n('','clips_grid_item')],[n('teste'),n('M123','caption')]])
        self.p.shell.return_value=''
        with patch('instagram.time.sleep'):
            app.prepare('content://media/external/video/media/1','M123')
            app.confirm('M123')
    def test_wronguser(self):
        app=Instagram(self.p,'teste')
        app.screen=Mock(return_value=[])
        with self.assertRaises(RuntimeError): app.profile()
    def test_slots(self):
        from datetime import datetime
        from ajustes import slot
        with patch.dict(os.environ,HORARIOS='12:00,19:00'):
            self.assertTrue(slot(datetime(2027,1,1,12,5)).endswith('T12:00'))
            self.assertIsNone(slot(datetime(2027,1,1,12,15)))
            self.assertEqual(slot(datetime(2027,1,1,19,0)),'2027-01-01')
    def test_cover_bank(self):
        with patch.dict(os.environ,CAPA='SIM',LEGENDAS='ARQUIVO',HASHTAGS='#meme'):
            self.d.item.return_value={'size':'123'}
            self.d.download.side_effect=['É hoje 😂'.encode(),b'\x89PNG\r\n\x1a\n',b'abc']
            self.go()
            self.assertIn('É hoje 😂 #meme M',self.app.prepare.call_args.args[1])
            self.assertEqual(self.p.clean.call_count,2)
    def test_missing_cover(self):
        with patch.dict(os.environ,CAPA='SIM'):
            self.d.item.side_effect=RuntimeError()
            with self.assertRaises(RuntimeError): self.go()
            self.p.session.assert_not_called()
    def test_archive(self):
        d=Drive.__new__(Drive); d.token='a'; d.folder='x'
        with patch.dict(os.environ,PUBLICADOS_ID='y'),patch('services.api',side_effect=[
                dict(parents=['x'],version='1',trashed=False,md5Checksum='abc'),dict(parents=['y'])]) as a:
            d.archive(self.f)
            self.assertIn('addParents=y',a.call_args.args[0])
    def test_no_cover_guess(self):
        app=Instagram(self.p,'teste')
        n=lambda t,b='[1,2][5,8]': ET.Element('node',{'enabled':'true','text':t,'bounds':b,
                                                    'package':'com.instagram.android'})
        app.screen=Mock(side_effect=[[n('Edit cover'),n('Add from gallery','[10,660][310,694]')],
                                     [n('other.png')]])
        with self.assertRaises(RuntimeError): app.cover([n('Edit cover')],'target.png')
        self.assertEqual(self.p.shell.call_count,2)
