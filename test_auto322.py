"""A prévia escolhe o conteúdo da fila. Android, Instagram e transporte são simulados."""
import hashlib
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import Mock, patch

import main
import services
from instagram import Instagram
import test_reel31 as flow
import test_legenda32 as campos
from test_capa import COVER, PICKER, summary
from test_downloads import files, HEADER, TARGET, OTHER
from test_mediastore import NAME
from test_player import SHORTCUT

VIDEO=b'\x00\x00\x00\x18ftypisomvideo-novo'
HASH=hashlib.md5(VIDEO).hexdigest()
NEW='meme_'+HASH[:16]+'.mp4'
PATH='/sdcard/Download/'+NEW
URI=services.DOCUMENT_BASE+NEW
LINK='https://example.invalid/privado?form=ocultar'
# A cópia antiga está visível e vem primeiro. O novo arquivo está na segunda posição.
LIST=files(HEADER,TARGET,OTHER.replace('nome_privado.mp4',NEW))


class AutoTests(unittest.TestCase):
    def setUp(self):
        flow.ReelFlowTests.setUp(self)
        self.enterContext(patch.dict(os.environ,REUSAR_MP4='AUTO',MODO='previa',TESTE_ID='previa-v322-01',
                                    IA_VISAO='NAO',IA_TELA='NAO',LEGENDA_REEL='Teste de legenda'))
        self.item=dict(id='novo',name='post_Video_by_pairulitozueiro.mp4',
                       size=str(len(VIDEO)),md5Checksum=HASH)
        self.drive.videos.return_value=[self.item]
        self.drive.download.return_value=VIDEO
        self.put=self.enterContext(patch('services.urlopen'))
        self.put.return_value.__enter__.return_value.status=200
        self.probe='MPMISSING'
        self.document=HASH+'  -'
        self.uploads=[]
        self.finished=False
        self.transfer_hash=HASH

    def ops(self,op,**data):
        if op=='uploadUrl':
            self.assertTrue(self.finished)
            self.assertEqual(data,dict(fileName=NEW))
            self.uploads.append(op)
            return {'presignedUrl':LINK}
        if op=='uploadFile':
            self.assertEqual(data,dict(id='7',url=LINK,uploadDest='/Download'))
            self.uploads.append(op)
            return {'status':1}
        return flow.ReelFlowTests.ops(self,op,**data)

    def shell(self,cmd):
        if cmd=='getprop sys.boot_completed':
            self.finished=True
            return '1'
        if 'echo MPMISSING' in cmd:
            self.assertIn(NEW,cmd)
            self.assertNotIn(NAME,cmd)
            if isinstance(self.probe,Exception): raise self.probe
            return self.probe
        if cmd.startswith('readlink'):
            self.assertIn(PATH,cmd)
            return PATH.replace('/sdcard','/storage/emulated/0')
        if cmd.startswith('md5sum '):
            self.assertIn(PATH,cmd)
            return self.transfer_hash+'  '+PATH
        if 'content read --uri' in cmd:
            self.assertIn(URI,cmd)
            return self.document
        if any(c in cmd for c in ('content query','scan_file','content delete','input keyevent 66')):
            self.fail('Comando fora da prévia.')
        return flow.ReelFlowTests.shell(self,cmd)

    def execute(self):
        main.run(self.db,self.drive,self.phone,'previa','2026-12-29')

    def preview(self):
        self.screens += [LIST,SHORTCUT,flow.DUP,campos.LABEL,campos.EDIT,summary(),COVER,PICKER,COVER,summary()]
        self.execute()
        self.assertEqual(self.screens,[])
        self.assertIn('Prévia validada',self.log.getvalue())
        self.assertIn('Desligamento confirmado. envStatus 2',self.log.getvalue())
        self.assertIn('input tap 240 356',self.actions)
        self.assertNotIn('input tap 87 356',self.actions)
        self.assertEqual(self.actions.count(campos.TYPE),1)
        self.assertEqual(self.actions.count(flow.CHECK),1)
        self.assertNotIn(flow.SHARE,self.actions)
        self.assertNotIn(LINK,self.log.getvalue())
        self.assertIsNone(self.db.execute('SELECT 1 FROM fila').fetchone())
        self.assertEqual(os.getenv('REUSAR_MP4'),'AUTO')
        self.drive.archive.assert_not_called()
        self.model.assert_not_called()
        self.api.assert_not_called()

    def test_new_mp4_and_old_title_visible(self):
        self.assertTrue(main.reserve(self.db,'previa'))
        self.preview()
        self.assertFalse(main.reserve(self.db,'previa'))
        self.assertEqual(self.uploads,['uploadUrl','uploadFile'])
        self.drive.download.assert_called_once_with(self.item)
        self.assertEqual(self.put.call_args.args[0].data,VIDEO)
        self.assertEqual(self.put.call_args.args[0].get_method(),'PUT')

    def test_existing_no_transfer(self):
        self.probe=HASH+'  -'
        self.preview()
        self.drive.download.assert_not_called()
        self.put.assert_not_called()
        self.assertFalse(self.uploads)

    def test_unknown_or_different_copy_no_overwrite(self):
        for status in ('MPUNAVAILABLE','', 'invalid','MPMISSING\nmore','0'*32+'  -',HASH[:16]+'0'*16+'  -'):
            self.probe=status
            with self.assertRaisesRegex(RuntimeError,'AUTO'): self.execute()
        self.drive.download.assert_not_called()
        self.put.assert_not_called()
        self.assertFalse(self.uploads)
        self.assertFalse(self.actions)

    def test_failed_probe_not_treated_as_absence(self):
        self.probe=TimeoutError()
        with self.assertRaises(TimeoutError): self.execute()
        self.drive.download.assert_not_called()
        self.assertIn('Desligamento confirmado',self.log.getvalue())

    def test_changed_drive_before_upload(self):
        self.drive.download.side_effect=RuntimeError('Conteúdo alterado no Drive')
        with self.assertRaisesRegex(RuntimeError,'alterado'): self.execute()
        self.assertFalse(self.uploads)
        self.assertFalse(self.actions)
        self.assertIn('Desligamento confirmado',self.log.getvalue())

    def test_wrong_document_after_transfer(self):
        self.document='0'*32+'  -'
        with self.assertRaisesRegex(RuntimeError,'difere do arquivo'): self.execute()
        self.assertFalse(self.actions)
        self.assertEqual(self.uploads,['uploadUrl','uploadFile'])
        self.assertIn('Desligamento confirmado',self.log.getvalue())

    def test_upload_incomplete_no_second_request(self):
        self.transfer_hash='0'*32
        with self.assertRaisesRegex(RuntimeError,'Transferência sem confirmação'): self.execute()
        self.assertEqual(self.uploads,['uploadUrl','uploadFile'])
        self.assertFalse(self.actions)
        self.assertIn('Desligamento confirmado',self.log.getvalue())

    def test_rejects_bad_config_before_phone(self):
        for config in ({'MODO':'publicar_reel','AUTORIZAR':'PUBLICAR @teste'}, {'MODO':'publicar'},
                       {'MODO':'galeria'},{'LIMPAR':'SIM'},{'AUTORIZAR':'PUBLICAR @teste'},
                       {'VIA_DOWNLOADS':'NAO'},{'VIA_PLAYER':'NAO'},{'CAPA':'SIM'},{'DOCUMENTOS_DIRETO':'NAO'}):
            with patch.dict(os.environ,**config),self.assertRaisesRegex(RuntimeError,'AUTO'):
                main.run(self.db,self.drive,self.phone,os.environ['MODO'],'2026-12-29')
        self.phone.call.assert_not_called()
        self.drive.videos.assert_not_called()

    def test_bad_input_before_power_on(self):
        for invalid in (dict(size='0'),dict(size=str(101*1024**2)),dict(size=None),
                        dict(md5Checksum='?'),dict(md5Checksum=hashlib.md5(b'').hexdigest())):
            self.drive.videos.return_value=[dict(self.item,**invalid)]
            with self.assertRaisesRegex(RuntimeError,'AUTO'): self.execute()
        self.phone.call.assert_not_called()

    def test_wrong_uri_before_opening_instagram(self):
        with patch.object(self.phone,'auto_copy',return_value=services.DOCUMENT_BASE+NAME):
            with self.assertRaisesRegex(RuntimeError,'Documento diferente'): self.execute()
        self.assertFalse(self.actions)
        self.drive.download.assert_not_called()

    def test_must_open_the_verified_name(self):
        for app in (Instagram(self.phone,'teste'),Instagram(self.phone,'teste',auto_name=NEW)):
            with self.assertRaises(RuntimeError): app._from_downloads(services.DOCUMENT_BASE+NAME)
        self.phone.shell.assert_not_called()

    def test_legacy_fixed_copy_is_still_strict(self):
        with patch.dict(os.environ,REUSAR_MP4=NAME),patch.object(self.phone,'shell',
                side_effect=['1','0'*32+'  /sdcard/Download/'+NAME]):
            with self.assertRaisesRegex(RuntimeError,'Nenhum reenvio'): self.execute()
        self.assertFalse(self.uploads)
        self.drive.download.assert_not_called()


class ProbeShellTests(unittest.TestCase):
    def test_probe_real_shell(self):
        with tempfile.TemporaryDirectory() as d, patch.dict(os.environ, MODO='previa',REUSAR_MP4='AUTO',
                VIA_PLAYER='SIM',VIA_DOWNLOADS='SIM',DOCUMENTOS_DIRETO='SIM',LIMPAR='NAO',AUTORIZAR='NAO'):
            p=services.Phone.__new__(services.Phone)
            p.gallery=Mock(return_value=URI)
            p.shell=lambda cmd: subprocess.run(['/bin/sh','-c',cmd.replace('/sdcard/Download',d+'/Download')],
                check=True,text=True,capture_output=True).stdout.strip()
            folder=Path(d)/'Download'
            with self.assertRaisesRegex(RuntimeError,'Nenhum envio'): p.auto_copy(HASH)
            folder.mkdir()
            (folder/NAME).write_bytes(b'outro arquivo')
            self.assertIsNone(p.auto_copy(HASH))
            dest=folder/NEW
            dest.write_bytes(b'conteudo diferente')
            with self.assertRaisesRegex(RuntimeError,'preservada'): p.auto_copy(HASH)
            self.assertEqual(dest.read_bytes(),b'conteudo diferente')
            dest.write_bytes(VIDEO)
            self.assertEqual(p.auto_copy(HASH),URI)
            p.gallery.assert_called_once_with(NEW,HASH,scan_first=True)
            self.assertEqual((folder/NAME).read_bytes(),b'outro arquivo')
