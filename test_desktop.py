import tempfile
import tkinter as tk
import unittest
from pathlib import Path
from unittest.mock import patch
import app
from theme import NAV

class DesktopTests(unittest.TestCase):
    def test_sidebar_views_initialize_at_minimum_size(self):
        try:
            root=tk.Tk()
        except tk.TclError as exc:
            self.skipTest(str(exc))
        with tempfile.TemporaryDirectory() as directory:
            try:
                root.geometry("1024x680")
                with patch.object(app,"ROOT",Path(directory)):
                    ui=app.App(root)
                    for name,_ in NAV:
                        ui.go(name)
                        root.update_idletasks()
                        self.assertEqual(ui.current_page,name)
                        self.assertEqual(ui.shell.current,name)
                    ui.close()
            finally:
                try: root.destroy()
                except tk.TclError: pass

if __name__=="__main__": unittest.main()
