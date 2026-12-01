"""Offline tests for uploading a new version of a resume from the profile page."""
import io
import os
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
import uuid
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from jobhunter import config, web  # noqa: E402

SAMPLE_DOCX = os.path.join(ROOT, "examples", "sample_resume.docx")


def docx_with_extra_skill(skill):
    """The sample resume with one more line in its Skills section."""
    with zipfile.ZipFile(SAMPLE_DOCX) as z:
        files = {n: z.read(n) for n in z.namelist()}
    xml = files["word/document.xml"].decode()
    xml = xml.replace("CompTIA A+, Network+", f"CompTIA A+, Network+, {skill}")
    files["word/document.xml"] = xml.encode()
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as z:
        for n, b in files.items():
            z.writestr(n, b)
    return out.getvalue()


class ResumeUploadTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        config.set_home(tempfile.mkdtemp())
        cls.srv = web.QuietHTTPServer(("127.0.0.1", 0), web.Handler)
        web.PORT = cls.srv.server_address[1]
        cls.base = f"http://127.0.0.1:{web.PORT}"
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()

    def upload(self, filename, data, **fields):
        b = "B" + uuid.uuid4().hex
        body = b"".join(f"--{b}\r\nContent-Disposition: form-data; name=\"{k}\"\r\n\r\n{v}\r\n".encode()
                        for k, v in fields.items())
        body += (f"--{b}\r\nContent-Disposition: form-data; name=\"resume\"; filename=\"{filename}\"\r\n"
                 f"Content-Type: application/octet-stream\r\n\r\n").encode() + data + f"\r\n--{b}--\r\n".encode()
        req = urllib.request.Request(self.base + "/upload", data=body, method="POST",
                                     headers={"Content-Type": f"multipart/form-data; boundary={b}",
                                              "Origin": self.base})
        with urllib.request.urlopen(req) as r:
            return r.read().decode()

    def test_new_version_replaces_slot_and_keeps_old_file(self):
        with open(SAMPLE_DOCX, "rb") as f:
            original = f.read()
        self.upload("resume.docx", original, label="IT")
        p = config.load_profile()
        self.assertEqual(p["resumes"], [{"label": "IT", "file": "resumes/resume.docx"}])
        self.assertIn("Upload new version", urllib.request.urlopen(self.base + "/settings").read().decode())

        # Same file name, new content: the old file must not be overwritten.
        page = self.upload("resume.docx", docx_with_extra_skill("Splunk"), replace="resumes/resume.docx")
        self.assertIn("Updated IT", page)
        p = config.load_profile()
        self.assertEqual(len(p["resumes"]), 1)
        self.assertEqual(p["resumes"][0]["label"], "IT")
        new_file = p["resumes"][0]["file"]
        self.assertNotEqual(new_file, "resumes/resume.docx")
        with open(config.path("resumes/resume.docx"), "rb") as f:
            self.assertEqual(f.read(), original)
        self.assertTrue(os.path.exists(config.path(new_file)))
        self.assertIn("splunk", p["skills"])

    def test_bad_files_are_refused(self):
        page = self.upload("resume.docx", b"not really a word file " * 20)
        self.assertIn("doesn&#x27;t look like a Word document", page)
        page = self.upload("resume.pdf", b"plain text pretending to be a pdf " * 20)
        self.assertIn("doesn&#x27;t look like a PDF", page)

    def test_other_sites_cannot_upload(self):
        req = urllib.request.Request(self.base + "/upload", data=b"x", method="POST",
                                     headers={"Content-Type": "multipart/form-data; boundary=x",
                                              "Origin": "https://evil.example"})
        with self.assertRaises(urllib.error.HTTPError) as e:
            urllib.request.urlopen(req)
        self.assertEqual(e.exception.code, 403)


if __name__ == "__main__":
    unittest.main()
