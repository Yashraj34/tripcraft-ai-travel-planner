from pathlib import Path
from streamlit.testing.v1 import AppTest
def test_demo_form():
    app=AppTest.from_file(str(Path(__file__).resolve().parents[1] / "app.py"),default_timeout=30).run()
    assert not app.exception
    app.selectbox[0].select("Goa")
    next(b for b in app.button if b.label=="Calculate trip estimate").click().run()
    assert not app.exception
    assert [(m.label,m.value) for m in app.metric]==[
        ("Per person","₹11,800.00"),("Group estimate","₹47,200.00")]
