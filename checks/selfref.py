"""Run the repo GUI checks with the reference taken by a separate PandaShot with no panels."""
import sys,json,tempfile,importlib,time
from pathlib import Path
R=Path(__file__).resolve().parent.parent; sys.path.insert(0,str(R/"checks"))
import gui_client as gc, t04_screenshot as t04, pikepdf
from PIL import Image
def take_ref(path,scale):
    with tempfile.TemporaryDirectory() as d:
        d=Path(d); (d/"cfg").mkdir()
        (d/"cfg/settings.json").write_text(json.dumps({"output_folder":str(d/"o"),"shortcut":"Cmd+Shift+F12","show_shot_button":False,"shot_button_pos":None,"last_mode":"screen"}))
        c=gc.AppClient(gc.get_app_path(),d/"cfg",d/"ctl"); c.start()
        try:
            assert not c.send({"action":"get_state"})["ui"]["shot_button_visible"]
            s=c.send({"action":"take_shot","mode":"screen","out_dir":str(d/"o"),"show_preview":False}); assert s.get("ok"),s
        finally: c.quit()
        with pikepdf.open(s["pdf_path"]) as p:
            im=p.pages[0].Resources.XObject["/Im0"]
            img=Image.frombytes("RGB",(int(im.Width),int(im.Height)),bytes(im.read_bytes())); icc=bytes(im.ColorSpace[1].read_bytes())
    a,b=[img.getpixel((int(x*scale),int(90*scale))) for x in (70,120)]
    if not(t04.pixel_close(a,t04.MARKER_A_RGB) and t04.pixel_close(b,t04.MARKER_B_RGB)): raise RuntimeError(f"markers missing {a} {b}")
    return img,icc
t04.take_ref=take_ref
def dialogs():
    import subprocess
    with tempfile.TemporaryDirectory() as d:
        d=Path(d); gc.ensure_helpers_built()
        c=gc.AppClient(gc.get_app_path(),d/"cfg",d/"ctl"); c.start()
        p=subprocess.Popen([str(gc.PATTERN_LOW_BIN),"--ready-file",str(d/"r")])
        try:
            assert gc.wait_for_file(d/"r",10); sc=float(json.loads((d/"r").read_text())["scale"])
            ref,icc=take_ref(None,sc)
            pdf=d/"x.pdf"; pdf.write_bytes(b"%PDF-1.4")
            for name,do,key in (("turn-off dialog",[{"action":"test_ui","what":"right_click_button"}],"turn_off_dialog_visible"),("save dialog",[{"action":"show_preview","pdf_path":str(pdf)},{"action":"test_ui","what":"save_as_click"}],"save_panel_visible")):
                for x in do: c.send(x)
                gc.wait_ui(c,key,True); time.sleep(.6)
                s=c.send({"action":"take_shot","mode":"screen","out_dir":str(d/"o"),"show_preview":False})
                print(name,"open during Shot:",t04.compare_pdf_to_ref(Path(s["pdf_path"]),ref,icc,sc) if s.get("ok") else s)
                c.send({"action":"test_ui","what":"turn_off_cancel" if "turn" in name else "save_as_cancel"}); gc.wait_ui(c,key,False)
        finally: p.terminate(); c.quit()
n=sys.argv[1]
sys.exit(dialogs() if n=="dialogs" else importlib.import_module(n).main())
