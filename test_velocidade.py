import os, subprocess, tempfile, unittest, random
from pathlib import Path
from unittest.mock import Mock, patch
from instagram import Instagram, ScreenError
from test_tela import xml, node

class Capture(unittest.TestCase):
    def capture(self,content,mode):
        with tempfile.TemporaryDirectory() as d, patch.dict(os.environ,OTIMIZAR=mode):
            Path(d,'screen').write_bytes(xml(node(content)))
            commands=[]
            def shell(cmd):
                commands.append(cmd)
                cmd=cmd.replace('/data/local/tmp/',d+'/')
                script='uiautomator() { cat screen > "$f"; }; '+cmd
                return subprocess.check_output(['/bin/sh','-c',script],cwd=d,text=True).strip()
            phone=Mock(shell=shell)
            result=Instagram(phone,'abc')._capture(True)
            self.assertEqual(result[0].get('text'),content)
            self.assertEqual(os.listdir(d),['screen'])
            return len(commands)

    def test_short_read(self):
        self.assertEqual(self.capture('Perfil','SIM'),1)
        self.assertEqual(self.capture('Perfil','NAO'),2)

    def test_long_read(self):
        content=random.Random(12).randbytes(2500).hex()
        n=self.capture(content,'SIM')
        self.assertGreater(n,1)
        self.assertEqual(n+1,self.capture(content,'NAO'))

    def test_cut(self):
        phone=Mock()
        phone.shell.side_effect=['MPUI:G:32:0:','']
        with patch.dict(os.environ,OTIMIZAR='SIM'),self.assertRaises(ScreenError):
            Instagram(phone,'abc')._capture(True)
        self.assertTrue(phone.shell.call_args.args[0].startswith('rm -f '))
