# -*- coding: utf-8 -*-
"""Windows desktop companion for LANFileShare_ImportFix.aia. Python 3.9+, standard library only."""
import socket, threading, time, uuid, json, shutil, hmac, http.client, ipaddress, os, queue
from pathlib import Path
from urllib.parse import quote_plus, unquote_plus, quote
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import tkinter as tk
from tkinter import ttk, filedialog, messagebox

UDP_PORT, HTTP_PORT = 3333, 8080
NETWORKS = tuple(ipaddress.ip_network(n) for n in ('10.0.0.0/8','172.16.0.0/12','192.168.0.0/16'))
def private_ip(value):
    a = ipaddress.IPv4Address(value)
    if not any(a in n for n in NETWORKS): raise ValueError('请输入局域网 IPv4 地址')
    return str(a)

def local_ip():
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        try:
            s.connect(('192.0.2.1', 9)); return s.getsockname()[0]
        except OSError: return '未知（运行 ipconfig 查看）'

class Service:
    def __init__(self, name, code, notify=lambda *a: None):
        self.name, self.code, self.notify = name, code, notify
        self.id = str(uuid.uuid4()); self.files = {}; self.peers = {}; self.lock = threading.RLock()
        self.running = False; self.udp = self.http = None
    def packet(self, kind):
        return f'LFS1|{kind}|{self.id}|{quote_plus(self.name)}|{HTTP_PORT}'.encode('utf-8')
    def start(self):
        owner = self
        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args): pass
            def do_GET(self):
                if not hmac.compare_digest(self.headers.get('X-LFS-Code','').encode(), owner.code.encode()):
                    self.send_error(403); return
                if self.path == '/files':
                    with owner.lock:
                        rows = [dict(id=k,name=p.name,size=p.stat().st_size) for k,p in owner.files.items() if p.is_file()]
                    data = json.dumps(rows, ensure_ascii=False).encode()
                    self.send_response(200); self.send_header('Content-Type','application/json; charset=utf-8'); self.send_header('Content-Length',str(len(data))); self.end_headers(); self.wfile.write(data); return
                if not self.path.startswith('/download/'):
                    self.send_error(404); return
                with owner.lock: p = owner.files.get(self.path[10:])
                if p is None: self.send_error(404); return
                try: f = p.open('rb')
                except OSError: self.send_error(404); return
                with f:
                    size = os.fstat(f.fileno()).st_size
                    self.send_response(200); self.send_header('Content-Type','application/octet-stream'); self.send_header('Content-Length',str(size)); self.send_header('Content-Disposition',"attachment; filename*=UTF-8''"+quote(p.name,safe='')); self.end_headers()
                    try:
                        remaining = size
                        while remaining:
                            data = f.read(min(65536,remaining))
                            if not data: raise IOError('文件在传输时发生变化')
                            self.wfile.write(data); remaining -= len(data)
                        owner.notify('status',f'已向手机发送：{p.name}')
                    except OSError: owner.notify('status',f'发送中断：{p.name}')
        try:
            self.http = ThreadingHTTPServer(('0.0.0.0',HTTP_PORT),Handler)
            self.udp = socket.socket(socket.AF_INET,socket.SOCK_DGRAM)
            self.udp.setsockopt(socket.SOL_SOCKET,socket.SO_BROADCAST,1)
            self.udp.bind(('',UDP_PORT)); self.udp.settimeout(0.5)
        except Exception:
            if self.http: self.http.server_close()
            if self.udp: self.udp.close()
            raise
        self.running = True
        threading.Thread(target=self.http.serve_forever,daemon=True).start()
        threading.Thread(target=self.listen,daemon=True).start()
        self.discover()
    def stop(self):
        self.running = False
        if self.udp: self.udp.close()
        if self.http: self.http.shutdown(); self.http.server_close()
    def discover(self):
        if self.running:
            try: self.udp.sendto(self.packet('Q'),('255.255.255.255',UDP_PORT))
            except OSError as e: self.notify('status',str(e))
    def listen(self):
        last = time.monotonic()
        while self.running:
            try:
                data, addr = self.udp.recvfrom(4096)
                tag,kind,ident,name,port = data.decode().split('|')
                port = int(port)
                if tag != 'LFS1' or kind not in ('Q','A') or ident == self.id or not 1024<=port<=65535: continue
                private_ip(addr[0])
                with self.lock: self.peers[ident] = (unquote_plus(name),addr[0],port,time.monotonic())
                if kind == 'Q': self.udp.sendto(self.packet('A'),(addr[0],UDP_PORT))
            except (OSError,ValueError): pass
            if time.monotonic()-last>=4:
                last=time.monotonic(); self.discover()
                with self.lock:
                    for k in list(self.peers):
                        if last-self.peers[k][3]>20: del self.peers[k]
    def request(self, ip, port, path):
        c = http.client.HTTPConnection(private_ip(ip),int(port),timeout=15)
        try:
            c.request('GET',path,headers={'X-LFS-Code':self.code,'Connection':'close'})
            r=c.getresponse()
            if r.status!=200: raise IOError(f'HTTP {r.status}'+('：访问码不一致' if r.status==403 else ''))
            return c,r
        except Exception: c.close(); raise
    def remote_files(self,ip,port):
        c,r=self.request(ip,port,'/files')
        try:
            rows=json.loads(r.read(4*1024*1024).decode('utf-8'))
            if not isinstance(rows,list): raise ValueError('文件列表格式错误')
            return [dict(id=str(x['id']),name=str(x['name']),size=int(x['size'])) for x in rows]
        finally: c.close()
    def download(self,ip,port,item,dest,progress=lambda *a:None):
        c,r=self.request(ip,port,'/download/'+quote(item['id'],safe=''))
        temp=dest.with_name('.'+dest.name+'.'+uuid.uuid4().hex+'.part')
        try:
            length=r.getheader('Content-Length'); expected=int(length) if length is not None else item['size']
            if item['size']>=0 and expected>=0 and expected!=item['size']: raise IOError('文件大小已变化，请刷新列表')
            n=0
            with temp.open('xb') as f:
                while True:
                    b=r.read(65536)
                    if not b: break
                    f.write(b); n+=len(b); progress(n,expected)
            if expected>=0 and n!=expected: raise IOError('下载不完整')
            os.replace(temp,dest)
        finally:
            c.close(); temp.unlink(missing_ok=True)

class App:
    def __init__(self,root):
        self.root=root; self.service=None; self.events=queue.Queue(); self.remote=[]; self.target=None; self.peer_rows=[]; self.shared_ids=[]; self.busy=False
        root.title('LAN FileShare · 电脑端'); root.geometry('850x640'); root.minsize(700,500)
        top=ttk.Frame(root,padding=12); top.pack(fill='x')
        self.name=tk.StringVar(value=socket.gethostname()); self.code=tk.StringVar(); self.status=tk.StringVar(value='请输入与手机相同的访问码，然后启动服务')
        ttk.Label(top,text='设备名称').grid(row=0,column=0); ttk.Entry(top,textvariable=self.name,width=22).grid(row=0,column=1,padx=5)
        ttk.Label(top,text='访问码').grid(row=0,column=2); ttk.Entry(top,textvariable=self.code,show='*',width=16).grid(row=0,column=3,padx=5)
        self.start_btn=ttk.Button(top,text='启动服务',command=self.start); self.start_btn.grid(row=0,column=4,padx=4)
        ttk.Label(top,text='本机 IP：'+local_ip()+'    UDP 3333 / HTTP 8080').grid(row=1,column=0,columnspan=5,sticky='w',pady=8)
        tabs=ttk.Notebook(root); tabs.pack(fill='both',expand=True,padx=12)
        a=ttk.Frame(tabs,padding=10); b=ttk.Frame(tabs,padding=10); tabs.add(a,text='在线设备 / 下载'); tabs.add(b,text='我的共享')
        bar=ttk.Frame(a); bar.pack(fill='x'); ttk.Button(bar,text='刷新设备',command=self.refresh).pack(side='left')
        self.ip=tk.StringVar(); ttk.Entry(bar,textvariable=self.ip,width=20).pack(side='left',padx=6); ttk.Button(bar,text='手动连接 IP',command=self.manual).pack(side='left')
        self.peers=tk.Listbox(a,height=6,exportselection=False); self.peers.pack(fill='x',pady=6); self.peers.bind('<Double-Button-1>',lambda e:self.select_peer())
        ttk.Button(a,text='查看选中设备的文件',command=self.select_peer).pack(anchor='w')
        self.files=tk.Listbox(a,exportselection=False); self.files.pack(fill='both',expand=True,pady=6)
        ttk.Button(a,text='下载选中文件',command=self.download).pack(anchor='w')
        ttk.Label(b,text='仅共享你主动选择的文件，手机可查看并下载。').pack(anchor='w')
        self.shared=tk.Listbox(b,exportselection=False); self.shared.pack(fill='both',expand=True,pady=8)
        buttons=ttk.Frame(b); buttons.pack(fill='x'); ttk.Button(buttons,text='添加共享文件',command=self.add).pack(side='left'); ttk.Button(buttons,text='取消选中共享',command=self.remove).pack(side='left',padx=6)
        ttk.Label(root,textvariable=self.status,wraplength=800,padding=10).pack(fill='x'); self.progress=ttk.Progressbar(root,maximum=100); self.progress.pack(fill='x',padx=12,pady=6)
        root.protocol('WM_DELETE_WINDOW',self.close); root.after(250,self.tick)
    def notify(self,*args): self.events.put(args)
    def start(self):
        if self.service: return
        code=self.code.get()
        if not code or not code.isascii() or any(ord(x)<33 or ord(x)>126 for x in code): messagebox.showerror('访问码','请输入非空英文或数字访问码，不能有空格'); return
        try:
            s=Service(self.name.get() or 'PC',code,self.notify); s.start(); self.service=s; self.start_btn.config(state='disabled'); self.status.set('服务已启动；如防火墙询问，请仅允许专用网络')
        except Exception as e: messagebox.showerror('启动失败',str(e))
    def ready(self):
        if not self.service: messagebox.showinfo('提示','请先启动服务'); return False
        return True
    def refresh(self):
        if self.ready(): self.service.discover()
    def add(self):
        if not self.ready(): return
        for x in filedialog.askopenfilenames():
            p=Path(x).resolve()
            if p.is_file():
                with self.service.lock: self.service.files[uuid.uuid4().hex]=p
        self.update_shared()
    def update_shared(self):
        self.shared.delete(0,'end')
        with self.service.lock: rows=list(self.service.files.items())
        self.shared_ids=[k for k,p in rows]
        for k,p in rows: self.shared.insert('end',str(p))
    def remove(self):
        sel=self.shared.curselection()
        if self.service and sel:
            with self.service.lock: self.service.files.pop(self.shared_ids[sel[0]],None)
            self.update_shared()
    def manual(self):
        try: ip=private_ip(self.ip.get().strip())
        except ValueError as e: messagebox.showerror('IP 错误',str(e)); return
        self.fetch(ip,HTTP_PORT)
    def select_peer(self):
        sel=self.peers.curselection()
        if sel:
            name,ip,port,_=self.peer_rows[sel[0]]; self.fetch(ip,port)
    def task(self,fn):
        if self.busy: messagebox.showinfo('提示','当前任务尚未完成'); return
        self.busy=True
        def run():
            try: fn()
            except Exception as e: self.notify('error',str(e))
            finally: self.notify('done')
        threading.Thread(target=run,daemon=True).start()
    def fetch(self,ip,port):
        if not self.ready(): return
        def work(): self.notify('files',(ip,port),self.service.remote_files(ip,port))
        self.task(work)
    def download(self):
        sel=self.files.curselection()
        if not sel or not self.target or self.busy: return
        item=self.remote[sel[0]]; ip,port=self.target
        name=item['name'].replace('\\','/').split('/')[-1]
        dest=filedialog.asksaveasfilename(initialfile=name or 'download',confirmoverwrite=True)
        if not dest:return
        def work():
            self.service.download(ip,port,item,Path(dest),lambda n,t:self.notify('progress',n,t)); self.notify('status','下载完成：'+dest)
        self.task(work)
    def tick(self):
        if self.service:
            with self.service.lock: rows=sorted(self.service.peers.values(),key=lambda x:(x[0],x[1],x[2]))
            if [x[:3] for x in rows]!=[x[:3] for x in self.peer_rows]:
                self.peer_rows=rows; self.peers.delete(0,'end')
                for n,ip,p,_ in rows:self.peers.insert('end',f'{n}   {ip}:{p}')
        while True:
            try: e=self.events.get_nowait()
            except queue.Empty: break
            if e[0]=='status': self.status.set(e[1])
            elif e[0]=='error': self.status.set(e[1]); messagebox.showerror('操作失败',e[1])
            elif e[0]=='done': self.busy=False
            elif e[0]=='files':
                self.target,self.remote=e[1:]; self.files.delete(0,'end')
                for x in self.remote:self.files.insert('end',f"{x['name']}   ({x['size']} 字节)")
                self.status.set(f'已读取 {self.target[0]} 的 {len(self.remote)} 个文件')
            elif e[0]=='progress':
                n,t=e[1:]; self.progress['value']=100*n/t if t>0 else 0; self.status.set(f'下载中：{n:,} / {t:,} 字节')
        self.root.after(250,self.tick)
    def close(self):
        if self.service:self.service.stop()
        self.root.destroy()

if __name__=='__main__':
    root=tk.Tk(); App(root); root.mainloop()
