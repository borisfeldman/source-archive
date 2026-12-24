import gzip
from pathlib import Path
import re
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from esphome.components import web_server


COMPONENTS = Path(__file__).resolve().parents[1] / "components"


class WebServerTest(unittest.TestCase):
    def generate(self, wifi: str, options: str) -> tuple[str, str, str]:
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "test.yaml").write_text(
                f"""\
esphome:
  name: archive-test
esp32:
  board: esp32dev
wifi:
  {wifi}
web_server:
  version: 3
  {options}
external_components:
  - source: {{type: local, path: "{COMPONENTS}"}}
source_archive:
  download_button: true
  download_path: /custom.zip
""",
                encoding="utf-8",
            )
            subprocess.run(
                [sys.executable, "-m", "esphome", "compile", "--only-generate", "test.yaml"],
                cwd=root,
                check=True,
            )
            src = root / ".esphome/build/archive-test/src"
            main = (src / "main.cpp").read_text(encoding="utf-8")
            defines = (src / "esphome/core/defines.h").read_text(encoding="utf-8")

        def resource(name: str) -> bytes:
            match = re.search(rf"ESPHOME_WEBSERVER_{name}\[\d*\] PROGMEM = \{{([^}}]+)", main)
            self.assertIsNotNone(match, name)
            return bytes(map(int, match[1].split(",")))

        html = resource("INDEX_HTML").decode()
        script = gzip.decompress(resource("JS_INCLUDE")).decode()
        return defines, html, script

    def test_local_v3_loads_both_scripts_without_a_hosted_frontend(self):
        defines, html, script = self.generate("ssid: TestNet", "local: true")
        self.assertNotIn("#define USE_WEBSERVER_LOCAL", defines)
        self.assertNotIn("https://", html)
        self.assertIn("/0.js", html)
        self.assertIn("esp-app", script)
        self.assertIn('const DOWNLOAD_PATH = "/custom.zip";', script)

    @unittest.skipUnless(hasattr(web_server, "serve_captive"), "No automatic AP mode")
    def test_ap_only_retains_captive_portal(self):
        defines, html, script = self.generate("ap: {ssid: TestAP}", "")
        self.assertIn("#define USE_WEBSERVER_CAPTIVE", defines)
        self.assertNotIn("#define USE_WEBSERVER_LOCAL", defines)
        self.assertNotIn("https://", html)
        self.assertIn("esp-app", script)

    def test_hosted_v3_does_not_embed_another_frontend(self):
        _, html, script = self.generate("ssid: TestNet", "local: false")
        self.assertIn("https://oi.esphome.io/v3/", html)
        self.assertIn("/0.js", html)
        self.assertNotIn("esp-app", script)
        self.assertIn('const DOWNLOAD_PATH = "/custom.zip";', script)
