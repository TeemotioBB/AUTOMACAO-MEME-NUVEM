import unittest
from unittest.mock import patch,MagicMock
import datetime as dt
import os, sqlite3
import agenda, services
from contextlib import nullcontext

CONFIG=dict(AGENDA='ATIVA',PERFIL='teste',PHONE_ID='123',PASTA_ID='origem',
            CONFERIR_ID='destino',HORARIOS='12:00,19:00',LEGENDA_REEL='Olá 😄',
            AUTORIZAR='PUBLICAR @teste')
VIDEO=dict(id='id1',name='meme.mp4',version='7',size='30',md5Checksum='a'*32)
NOW=dt.datetime(2026,12,31,19,0,tzinfo=agenda.TZ)

class Scheduler(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.dict(os.environ,CONFIG,clear=True))
        self.db=sqlite3.connect(':memory:',isolation_level=None)
        self.addCleanup(self.db.close)
        self.drive=self.enterContext(patch('agenda.Drive')).return_value
        self.drive.folder='origem'
        self.drive.videos.return_value=[VIDEO]
        self.phone=self.enterContext(patch('agenda.Phone')).return_value
        self.phone.auto_copy.return_value=services.DOCUMENT_BASE+services.auto_mp4('a'*32)
        self.app=self.enterContext(patch('main.Instagram')).return_value
        self.app.share_reel.side_effect=lambda caption,save:save()
        self.enterContext(patch('main.colar.session',return_value=nullcontext(MagicMock())))
        self.enterContext(patch('main.time.sleep'))

    def tick(self,mode='ATIVA',now=NOW):
        with agenda.settings({'AGENDA':mode}):
            with agenda.settings(agenda.pages()[0][1]):
                agenda.tick(self.db,mode,now)

    def test_once(self):
        self.tick()
        self.tick(now=NOW+dt.timedelta(minutes=5))
        self.tick(now=NOW+dt.timedelta(days=1))
        self.app.share_reel.assert_called_once()
        self.app.confirm.assert_not_called()
        self.drive.review.assert_called_once_with('id1','a'*32,'7','destino')
        self.assertEqual(self.db.execute('SELECT estado FROM fila').fetchone(),('a_conferir',))

    def test_no_copy(self):
        self.phone.auto_copy.return_value=None
        self.phone.transfer.return_value=services.DOCUMENT_BASE+services.auto_mp4('a'*32)
        self.tick()
        self.phone.transfer.assert_called_once()
        self.app.share_reel.assert_called_once()

    def test_timeout(self):
        def timeout(caption,save):
            save()
            raise TimeoutError
        self.app.share_reel.side_effect=timeout
        with self.assertRaises(TimeoutError): self.tick()
        self.drive.review.assert_called_once()
        self.tick(now=NOW+dt.timedelta(days=1))
        self.app.share_reel.assert_called_once()

    def test_before(self):
        self.app.prepare.side_effect=TimeoutError
        with self.assertRaises(TimeoutError): self.tick()
        self.drive.review.assert_not_called()
        self.app.share_reel.assert_not_called()

    def test_move_retry(self):
        self.drive.review.side_effect=[TimeoutError,None]
        self.tick()
        self.tick(now=NOW+dt.timedelta(minutes=20))
        self.assertEqual(self.drive.review.call_count,2)
        self.app.share_reel.assert_called_once()

    def test_preview(self):
        self.tick('PREVIA')
        self.app.prepare.assert_called_once()
        self.app.share_reel.assert_not_called()
        self.drive.review.assert_not_called()

    def test_idle(self):
        self.tick(now=NOW-dt.timedelta(minutes=1))
        self.tick('SIMULAR')
        self.drive.videos.assert_not_called()
        self.phone.session.assert_not_called()

    def test_empty(self):
        self.drive.videos.return_value=[]
        self.tick()
        self.phone.session.assert_not_called()

    def test_pages(self):
        os.environ.update({k+'_2':v for k,v in CONFIG.items()})
        with self.assertRaises(RuntimeError): agenda.pages()
        os.environ.update(PERFIL_2='outra',PHONE_ID_2='456',PASTA_ID_2='in2',
                          CONFERIR_ID_2='out2',AUTORIZAR_2='PUBLICAR @outra')
        a,b=agenda.pages()
        self.assertNotEqual(a[2],b[2])
        self.assertEqual(b[1]['PHONE_ID'],'456')

    def test_isolation(self):
        os.environ.update({k+'_2':v for k,v in CONFIG.items()})
        os.environ.update(PERFIL_2='outra',PHONE_ID_2='456',PASTA_ID_2='in2',
                          CONFERIR_ID_2='out2',AUTORIZAR_2='PUBLICAR @outra')
        from tempfile import TemporaryDirectory
        with TemporaryDirectory() as path:
            configs=[(m,c,path+'/'+c['PERFIL']) for m,c,p in agenda.pages()]
            with patch('agenda.pages',return_value=configs),patch('agenda.os.path.ismount',return_value=True),patch('agenda.open',create=True),patch('agenda.fcntl.flock'),patch('agenda.tick',side_effect=[TimeoutError,None]) as tick:
                with self.assertRaises(SystemExit): agenda.main()
                self.assertEqual(tick.call_count,2)

    def test_changed(self):
        d=services.Drive.__new__(services.Drive)
        d.folder='origem'
        d.token='test'
        fresh=dict(VIDEO,version='8',parents=['origem'],trashed=False,mimeType='video/mp4')
        with patch('services.api',return_value=fresh) as api:
            with self.assertRaises(RuntimeError): d.review('id1','a'*32,'7','destino')
            api.assert_called_once()

    def test_release(self):
        self.tick()
        os.environ['LIBERAR_REF']=self.db.execute('SELECT ref FROM fila').fetchone()[0]
        self.tick(now=NOW+dt.timedelta(days=1))
        self.assertEqual(self.app.share_reel.call_count,2)

    def test_midnight(self):
        os.environ['HORARIOS']='23:58'
        self.tick(now=NOW.replace(hour=0,minute=1))
        self.assertEqual(self.db.execute('SELECT dia FROM fila').fetchone()[0],'2026-12-30T23:58')

    def test_move_exact(self):
        d=services.Drive.__new__(services.Drive)
        d.folder='origem'
        d.token='test'
        fresh=dict(VIDEO,parents=['origem'],trashed=False,mimeType='video/mp4')
        with patch('services.api',side_effect=[fresh,{'parents':['destino']}]) as api:
            d.review('id1','a'*32,'7','destino')
            url,body,token,method=api.call_args.args
            self.assertIn('removeParents=origem',url)
            self.assertIn('addParents=destino',url)
            self.assertEqual((body,method),({},'PATCH'))

    def test_parallel(self):
        from threading import Event
        started,ready=Event(),Event()
        self.phone.auto_copy.return_value=None
        self.phone.transfer.return_value=services.DOCUMENT_BASE+services.auto_mp4('a'*32)
        def download(f):
            started.set()
            self.assertTrue(ready.wait(3))
            return b'video'
        def enter(*args):
            self.assertTrue(started.wait(3))
            ready.set()
            return nullcontext(MagicMock())
        self.drive.download.side_effect=download
        with patch('main.colar.session',side_effect=enter),patch.dict(os.environ,OTIMIZAR='SIM'):
            self.tick()
        self.drive.download.assert_called_once()
        self.app.share_reel.assert_called_once()

    def test_download_error(self):
        self.phone.auto_copy.return_value=None
        self.drive.download.side_effect=RuntimeError('Drive')
        with self.assertRaisesRegex(RuntimeError,'Drive'): self.tick()
        self.phone.stage.assert_not_called()
        self.app.prepare.assert_not_called()
        self.drive.review.assert_not_called()

    def test_cached(self):
        self.tick()
        self.drive.download.assert_not_called()
        self.app.share_reel.assert_called_once()

    def test_classic(self):
        with patch.dict(os.environ,OTIMIZAR='NAO'):
            self.tick()
        self.app.share_reel.assert_called_once()
