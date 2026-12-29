import unittest,sqlite3,os,contextlib,hashlib
from unittest.mock import Mock,patch
from main import run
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
        hint=n('Escreva uma legenda e adicione hashtags...','caption','android.widget.EditText')
        done=n('M123','caption','android.widget.EditText')
        novo=[done,n('Editar capa'),n('Compartilhar')]
        def at(node,b): node.set('bounds',b); return node
        roll=[at(n(''),'[0,0][720,1600]'),at(n('','gallery_thumbnail'),'[0,200][240,520]')]
        app.screen=Mock(side_effect=[[n('Perfil')],profile,[n('Avançar')],[hint,n('Compartilhar')],novo,
            [n('Adicionar do rolo da câmera')],roll,[n('Concluir')],novo,novo,
            [n('Perfil')],profile,[n('','clips_grid_item')],[n('teste'),n('M123','caption')]])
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
        n=lambda t: ET.Element('node',{'enabled':'true','text':t,'bounds':'[1,2][5,8]'})
        app.screen=Mock(side_effect=[[n('Add from gallery')],[n('')]])
        with self.assertRaises(RuntimeError): app.cover([n('Edit cover')])
        self.assertEqual(self.p.shell.call_count,2)
    def test_plain_caption(self):
        from instagram import plain
        self.assertEqual(plain("Essa página 😂 M1a'$"),'Essa pagina M1a')
