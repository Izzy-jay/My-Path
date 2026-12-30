import tempfile
import tkinter as tk
import unittest
from pathlib import Path
from datetime import date
from store import Store
from activity_chart import ActivityChart, METRICS

class ChartTests(unittest.TestCase):
    def test_range_metric_and_hover_use_local_records(self):
        try: root=tk.Tk()
        except tk.TclError as exc: self.skipTest(str(exc))
        root.withdraw()
        with tempfile.TemporaryDirectory() as directory:
            store=Store(Path(directory)/"test.db")
            try:
                store.ship("Draft",1,"Draft","Problem","Useful","draft.md","","Writing")
                store.write("INSERT INTO deep_work(minutes,type,note,date) VALUES(?,?,?,?)",
                    (90,"Production / Building","Draft",date.today().isoformat()))
                state={}
                chart=ActivityChart(root,store,state)
                root.update_idletasks()
                chart.set_range("1W")
                self.assertEqual(len(chart.values),7)
                self.assertEqual(sum(v for _,v in chart.values),1)
                chart.metric.set(METRICS[1])
                chart.change()
                self.assertEqual(sum(v for _,v in chart.values),1.5)
                self.assertEqual(state["metric"],METRICS[1])
                self.assertEqual(state["range"],"1W")
            finally:
                root.destroy()
                store.close()

if __name__=="__main__": unittest.main()
