import os, re, json, shutil, uuid
from kivy.app import App
from kivy.clock import Clock, mainthread
from kivy.core.window import Window
from kivy.metrics import dp
from kivy.uix.behaviors import ButtonBehavior
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.gridlayout import GridLayout
from kivy.uix.image import Image
from kivy.uix.label import Label
from kivy.uix.popup import Popup
from kivy.uix.scrollview import ScrollView
from kivy.uix.textinput import TextInput
from jnius import autoclass
from android import activity
from android.runnable import run_on_ui_thread

SKIP_MS, HIDE_S, SPEEDS = 10000, 4, [1.0, 1.25, 1.5, 2.0, 0.75]

J = autoclass
Act = J('org.kivy.android.PythonActivity').mActivity
Intent = J('android.content.Intent')
PLAYER = 'org.elpollopaco.videoteca.PlayerActivity'

def natural(x):
    return [int(t) if t.isdigit() else t.lower() for t in re.split(r'(\d+)', x['name'])]

class Tap(ButtonBehavior, Image):
    pass

def btn(text, fn, **kw):
    return Button(text=text, on_release=lambda *a: fn(), **kw)

def menu(title, options):
    box = BoxLayout(orientation='vertical', spacing=dp(4))
    scroll = ScrollView(); scroll.add_widget(box)
    box.size_hint_y = None
    box.bind(minimum_height=box.setter('height'))
    pop = Popup(title=title, content=scroll, size_hint=(.5, .85))
    for text, fn in options:
        box.add_widget(btn(text, lambda f=fn: (pop.dismiss(), f()),
                           size_hint_y=None, height=dp(48)))
    pop.open()

class Videoteca(App):
    title = 'Videoteca'

    def build(self):
        self.path = os.path.join(self.user_data_dir, 'biblioteca.json')
        self.data = {'folders': [], 'videos': []}
        if os.path.exists(self.path):
            with open(self.path, encoding='utf-8') as f:
                self.data = json.load(f)
        self.folder, self.pick_target = None, None
        activity.bind(on_activity_result=self.on_result)
        Window.bind(on_keyboard=self.on_key)
        Window.softinput_mode = 'below_target'
        root = BoxLayout(orientation='vertical', padding=dp(8), spacing=dp(8))
        top = BoxLayout(size_hint_y=None, height=dp(48), spacing=dp(6))
        self.back = btn('Inicio', lambda: self.open_folder(None), size_hint_x=.12)
        self.head = Label(size_hint_x=.28, shorten=True, halign='center')
        self.head.bind(size=self.head.setter('text_size'))
        self.search = TextInput(hint_text='Buscar', multiline=False, size_hint_x=.3)
        self.search.bind(text=lambda *a: self.refresh())
        for w in (self.back, self.head, self.search,
                  btn('+ Videos', lambda: self.pick(None), size_hint_x=.15),
                  btn('+ Carpeta', self.new_folder, size_hint_x=.15)):
            top.add_widget(w)
        self.grid = GridLayout(size_hint_y=None, spacing=dp(10),
                               row_default_height=dp(170), row_force_default=True)
        self.grid.bind(minimum_height=self.grid.setter('height'))
        scroll = ScrollView(); scroll.add_widget(self.grid)
        root.add_widget(top); root.add_widget(scroll)
        Window.bind(width=lambda *a: self.refresh())
        self.refresh()
        return root

    def save(self):
        with open(self.path + '.tmp', 'w', encoding='utf-8') as f:
            json.dump(self.data, f, ensure_ascii=False)
        os.replace(self.path + '.tmp', self.path)

    def refresh(self):
        g, q = self.grid, self.search.text.strip().lower()
        g.clear_widgets()
        g.cols = max(2, int(Window.width / dp(180)))
        here = next((f for f in self.data['folders'] if f['id'] == self.folder), None)
        self.head.text = here['name'] if here else 'Mi biblioteca'
        if not here and not q:
            for f in sorted(self.data['folders'], key=natural):
                self.card(f, f.get('icon'), 'CARPETA', f['name'],
                          lambda f=f: self.open_folder(f['id']), lambda f=f: self.folder_menu(f))
        vids = sorted([v for v in self.data['videos']
                       if (q in v['name'].lower() if q else v['folder'] == self.folder)], key=natural)
        for i, v in enumerate(vids):
            pct = 100 * v.get('pos', 0) // v['dur'] if v.get('dur') else 0
            self.card(v, v.get('cover') or v.get('thumb'), 'VIDEO',
                      v['name'] + (' (%d%%)' % pct if pct else ''),
                      lambda i=i, l=vids: self.play(l, i), lambda v=v: self.video_menu(v))

    def card(self, item, img, kind, text, open_fn, menu_fn):
        box = BoxLayout(orientation='vertical')
        if img and os.path.exists(img):
            box.add_widget(Tap(source=img, fit_mode='contain', on_release=lambda *a: open_fn()))
        else:
            box.add_widget(btn(kind, open_fn, background_color=(.3, .5, .9, 1)))
        row = BoxLayout(size_hint_y=None, height=dp(40))
        lab = Label(text=text, shorten=True, halign='left', valign='middle', markup=False)
        lab.bind(size=lab.setter('text_size'))
        row.add_widget(lab)
        row.add_widget(btn('...', menu_fn, size_hint_x=None, width=dp(40)))
        box.add_widget(row)
        self.grid.add_widget(box)

    def open_folder(self, fid):
        self.folder = fid
        self.search.text = ''
        self.refresh()

    def play(self, items, i):
        info = {'index': i, 'items': [{'uri': v['uri'], 'name': v['name'],
                'sub': v.get('sub', ''), 'pos': v.get('pos', 0)} for v in items]}
        it = Intent()
        it.setClassName(Act, PLAYER)
        it.putExtra('data', json.dumps(info))
        Act.startActivityForResult(it, 8)

    def ask(self, title, value, done):
        box = BoxLayout(orientation='vertical', spacing=dp(6))
        inp = TextInput(text=value, multiline=False)
        pop = Popup(title=title, content=box, size_hint=(.7, None), height=dp(180),
                    pos_hint={'top': 1})
        def ok():
            if inp.text.strip():
                done(inp.text.strip()); pop.dismiss(); self.save(); self.refresh()
        box.add_widget(inp); box.add_widget(btn('Guardar', ok))
        pop.open()

    def new_folder(self):
        self.ask('Nueva carpeta', '', lambda n: self.data['folders'].append(
            {'id': uuid.uuid4().hex, 'name': n}))

    def change(self, item, **kw):
        item.update(kw); self.save(); self.refresh()

    def folder_menu(self, f):
        def delete():
            for v in self.data['videos']:
                if v['folder'] == f['id']: v['folder'] = None
            self.data['folders'].remove(f); self.save(); self.refresh()
        menu(f['name'], [
            ('Cambiar nombre', lambda: self.ask('Nombre', f['name'], lambda n: f.update(name=n))),
            ('Poner icono', lambda: self.pick((f, 'icon'))),
            ('Quitar icono', lambda: self.change(f, icon=None)),
            ('Eliminar carpeta (los videos vuelven al inicio)', delete)])

    def video_menu(self, v):
        def move():
            dest = [{'id': None, 'name': 'Inicio'}] + sorted(self.data['folders'], key=natural)
            menu('Mover a', [(d['name'], lambda d=d: self.change(v, folder=d['id'])) for d in dest])
        def delete():
            self.data['videos'].remove(v); self.save(); self.refresh()
        menu(v['name'], [
            ('Cambiar nombre', lambda: self.ask('Nombre', v['name'], lambda n: v.update(name=n))),
            ('Poner portada', lambda: self.pick((v, 'cover'))),
            ('Quitar portada', lambda: self.change(v, cover=None)),
            ('Mover a carpeta', move),
            ('Quitar subtítulos importados', lambda: self.change(v, sub='')),
            ('Ver desde el principio', lambda: self.change(v, pos=0)),
            ('Quitar de la biblioteca', delete)])

    def pick(self, target):
        self.pick_target = target
        i = Intent('android.intent.action.OPEN_DOCUMENT')
        i.addCategory('android.intent.category.OPENABLE')
        i.setType('image/*' if target else 'video/*')
        if not target:
            i.putExtra('android.intent.extra.ALLOW_MULTIPLE', True)
        Act.startActivityForResult(i, 7)

    @mainthread
    def on_result(self, request, result, data):
        if request == 8 and data:
            back = {x['uri']: x for x in json.loads(data.getStringExtra('data'))}
            for v in self.data['videos']:
                if v['uri'] in back: v.update(back[v['uri']])
            self.save(); self.refresh()
            return
        if request != 7 or result != -1 or not data: return
        clip = data.getClipData()
        uris = [clip.getItemAt(n).getUri() for n in range(clip.getItemCount())] if clip else [data.getData()]
        res = Act.getContentResolver()
        for uri in uris:
            if self.pick_target:
                item, key = self.pick_target
                ext = {'image/png': '.png', 'image/webp': '.webp'}.get(res.getType(uri), '.jpg')
                dst = os.path.join(self.user_data_dir, uuid.uuid4().hex + ext)
                fd = res.openFileDescriptor(uri, 'r').detachFd()
                with os.fdopen(fd, 'rb') as src, open(dst, 'wb') as out:
                    shutil.copyfileobj(src, out)
                item[key] = dst
            else:
                res.takePersistableUriPermission(uri, 1)
                if any(v['uri'] == uri.toString() for v in self.data['videos']): continue
                name = 'Video'
                c = res.query(uri, None, None, None, None)
                if c and c.moveToFirst():
                    name = os.path.splitext(c.getString(c.getColumnIndex('_display_name')))[0]
                    c.close()
                self.data['videos'].append({'uri': uri.toString(), 'name': name,
                    'folder': self.folder, 'pos': 0, 'thumb': self.thumb(uri)})
        self.save(); self.refresh()

    def thumb(self, uri):
        try:
            r = J('android.media.MediaMetadataRetriever')()
            r.setDataSource(Act, uri)
            bmp = r.getFrameAtTime(60000000)
            r.release()
            if not bmp: return None
            dst = os.path.join(self.user_data_dir, uuid.uuid4().hex + '.jpg')
            out = J('java.io.FileOutputStream')(dst)
            small = J('android.graphics.Bitmap').createScaledBitmap(
                bmp, 320, max(1, 320 * bmp.getHeight() // bmp.getWidth()), True)
            small.compress(J('android.graphics.Bitmap$CompressFormat').JPEG, 80, out)
            out.close()
            return dst
        except Exception as e:
            print('miniatura:', e)
            return None

    def on_key(self, window, key, *args):
        if key != 27: return False
        if self.folder:
            self.open_folder(None); return True
        return False

    @run_on_ui_thread
    def immersive(self):
        Act.getWindow().getDecorView().setSystemUiVisibility(5894)

    def on_start(self):
        self.immersive()

    def on_pause(self):
        self.save()
        return True

    def on_resume(self):
        self.immersive()

if __name__ == '__main__':
    Videoteca().run()
