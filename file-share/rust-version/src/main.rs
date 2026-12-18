use axum::{
    body::Body,
    extract::{Path as AxumPath, State},
    http::{header, HeaderMap, HeaderValue, StatusCode},
    response::Response,
    routing::get,
    Json, Router,
};
use bytes::Bytes;
use eframe::egui;
use percent_encoding::{percent_decode_str, utf8_percent_encode, AsciiSet, CONTROLS};
use reqwest::blocking::Client;
use serde::{Deserialize, Serialize};
use std::{
    collections::HashMap,
    io::{Read, Write},
    net::{Ipv4Addr, SocketAddr, TcpListener, UdpSocket},
    path::{Path, PathBuf},
    sync::{
        atomic::{AtomicBool, Ordering},
        mpsc::{self, Receiver, Sender},
        Arc, Mutex, RwLock,
    },
    thread,
    time::{Duration, Instant},
};
use subtle::ConstantTimeEq;
use tempfile::NamedTempFile;
use tokio::{io::AsyncReadExt, sync::oneshot};
use uuid::Uuid;

const UDP_PORT: u16 = 3333;
const HTTP_PORT: u16 = 8080;
const HTTP_TIMEOUT: Duration = Duration::from_secs(15);
const MAX_FILE_LIST_BYTES: usize = 4 * 1024 * 1024;
const CONTENT_DISPOSITION_SET: &AsciiSet = &CONTROLS
    .add(b' ')
    .add(b'!')
    .add(b'$')
    .add(b'&')
    .add(b'\'')
    .add(b'(')
    .add(b')')
    .add(b'*')
    .add(b'+')
    .add(b',')
    .add(b';')
    .add(b'=')
    .add(b'@')
    .add(b'"')
    .add(b'#')
    .add(b'%')
    .add(b'/')
    .add(b':')
    .add(b'<')
    .add(b'>')
    .add(b'?')
    .add(b'[')
    .add(b'\\')
    .add(b']')
    .add(b'^')
    .add(b'`')
    .add(b'{')
    .add(b'|')
    .add(b'}');

type SharedFiles = Arc<RwLock<HashMap<String, PathBuf>>>;
type SharedPeers = Arc<Mutex<HashMap<String, Peer>>>;
type Events = Sender<Event>;

#[derive(Clone, Debug)]
struct Peer {
    name: String,
    ip: String,
    port: u16,
    seen: Instant,
}

#[derive(Clone, Debug, Deserialize, Serialize)]
struct RemoteFile {
    id: String,
    name: String,
    size: u64,
}

enum Event {
    Status(String),
    Error(String),
    Files {
        ip: String,
        port: u16,
        files: Vec<RemoteFile>,
    },
    Progress(u64, u64),
    Done,
}

#[derive(Clone)]
struct HttpState {
    code: String,
    files: SharedFiles,
    events: Events,
}

struct Service {
    name: String,
    code: String,
    id: String,
    files: SharedFiles,
    peers: SharedPeers,
    udp: Arc<UdpSocket>,
    running: Arc<AtomicBool>,
    shutdown: Option<oneshot::Sender<()>>,
}

impl Service {
    fn start(name: String, code: String, events: Events) -> Result<Self, String> {
        let http_listener = TcpListener::bind(("0.0.0.0", HTTP_PORT))
            .map_err(|e| format!("HTTP 端口 {HTTP_PORT} 无法监听：{e}"))?;
        http_listener
            .set_nonblocking(true)
            .map_err(|e| format!("设置 HTTP 监听失败：{e}"))?;

        let udp = UdpSocket::bind(("0.0.0.0", UDP_PORT))
            .map_err(|e| format!("UDP 端口 {UDP_PORT} 无法监听：{e}"))?;
        udp.set_broadcast(true)
            .map_err(|e| format!("启用 UDP 广播失败：{e}"))?;
        udp.set_read_timeout(Some(Duration::from_millis(500)))
            .map_err(|e| format!("设置 UDP 超时失败：{e}"))?;

        let id = Uuid::new_v4().to_string();
        let files = Arc::new(RwLock::new(HashMap::new()));
        let peers = Arc::new(Mutex::new(HashMap::new()));
        let running = Arc::new(AtomicBool::new(true));
        let (shutdown_tx, shutdown_rx) = oneshot::channel();
        let http_state = HttpState {
            code: code.clone(),
            files: Arc::clone(&files),
            events: events.clone(),
        };
        let http_events = events.clone();

        thread::Builder::new()
            .name("lan-fileshare-http".to_owned())
            .spawn(move || {
                let runtime = match tokio::runtime::Builder::new_multi_thread()
                    .enable_all()
                    .build()
                {
                    Ok(runtime) => runtime,
                    Err(error) => {
                        let _ =
                            http_events.send(Event::Error(format!("HTTP 服务启动失败：{error}")));
                        return;
                    }
                };
                runtime.block_on(async move {
                    let listener = match tokio::net::TcpListener::from_std(http_listener) {
                        Ok(listener) => listener,
                        Err(error) => {
                            let _ = http_state
                                .events
                                .send(Event::Error(format!("HTTP 服务启动失败：{error}")));
                            return;
                        }
                    };
                    let app = Router::new()
                        .route("/files", get(list_files))
                        .route("/download/{id}", get(download_file))
                        .with_state(http_state);
                    if let Err(error) = axum::serve(listener, app)
                        .with_graceful_shutdown(async {
                            let _ = shutdown_rx.await;
                        })
                        .await
                    {
                        eprintln!("HTTP 服务异常：{error}");
                    }
                });
            })
            .map_err(|e| format!("无法创建 HTTP 服务线程：{e}"))?;

        let udp = Arc::new(udp);
        let listener_socket = Arc::clone(&udp);
        let listener_peers = Arc::clone(&peers);
        let listener_running = Arc::clone(&running);
        let listener_events = events.clone();
        let listener_id = id.clone();
        let listener_name = name.clone();
        thread::Builder::new()
            .name("lan-fileshare-discovery".to_owned())
            .spawn(move || {
                listen_for_peers(
                    listener_socket,
                    listener_peers,
                    listener_running,
                    listener_events,
                    listener_id,
                    listener_name,
                )
            })
            .map_err(|e| format!("无法创建设备发现线程：{e}"))?;

        let service = Self {
            name,
            code,
            id,
            files,
            peers,
            udp,
            running,
            shutdown: Some(shutdown_tx),
        };
        service.discover();
        Ok(service)
    }

    fn packet(&self, kind: char) -> Vec<u8> {
        format!(
            "LFS1|{kind}|{}|{}|{HTTP_PORT}",
            self.id,
            form_encode(&self.name)
        )
        .into_bytes()
    }

    fn discover(&self) {
        if self.running.load(Ordering::Relaxed) {
            if let Err(error) = self.udp.send_to(
                &self.packet('Q'),
                SocketAddr::from(([255, 255, 255, 255], UDP_PORT)),
            ) {
                eprintln!("发送设备发现广播失败：{error}");
            }
        }
    }

    fn peer_list(&self) -> Vec<Peer> {
        let Ok(peers) = self.peers.lock() else {
            return Vec::new();
        };
        let mut result: Vec<_> = peers.values().cloned().collect();
        result.sort_by(|a, b| (&a.name, &a.ip, a.port).cmp(&(&b.name, &b.ip, b.port)));
        result
    }

    fn stop(&mut self) {
        self.running.store(false, Ordering::Relaxed);
        if let Some(shutdown) = self.shutdown.take() {
            let _ = shutdown.send(());
        }
    }
}

impl Drop for Service {
    fn drop(&mut self) {
        self.stop();
    }
}

async fn list_files(
    State(state): State<HttpState>,
    headers: HeaderMap,
) -> Result<Json<Vec<RemoteFile>>, StatusCode> {
    authorize(&state.code, &headers)?;
    let rows = state
        .files
        .read()
        .map_err(|_| StatusCode::INTERNAL_SERVER_ERROR)?;
    let mut files = Vec::new();
    for (id, path) in rows.iter() {
        if let Ok(metadata) = std::fs::metadata(path) {
            if metadata.is_file() {
                files.push(RemoteFile {
                    id: id.clone(),
                    name: path
                        .file_name()
                        .unwrap_or_default()
                        .to_string_lossy()
                        .into_owned(),
                    size: metadata.len(),
                });
            }
        }
    }
    Ok(Json(files))
}

async fn download_file(
    State(state): State<HttpState>,
    headers: HeaderMap,
    AxumPath(id): AxumPath<String>,
) -> Result<Response, StatusCode> {
    authorize(&state.code, &headers)?;
    let path = {
        let files = state
            .files
            .read()
            .map_err(|_| StatusCode::INTERNAL_SERVER_ERROR)?;
        files.get(&id).cloned().ok_or(StatusCode::NOT_FOUND)?
    };
    let file = tokio::fs::File::open(&path)
        .await
        .map_err(|_| StatusCode::NOT_FOUND)?;
    let metadata = file.metadata().await.map_err(|_| StatusCode::NOT_FOUND)?;
    let size = metadata.len();
    let filename = path
        .file_name()
        .unwrap_or_default()
        .to_string_lossy()
        .into_owned();
    let encoded_name = utf8_percent_encode(&filename, CONTENT_DISPOSITION_SET);
    let disposition =
        HeaderValue::from_str(&format!("attachment; filename*=UTF-8''{encoded_name}"))
            .map_err(|_| StatusCode::INTERNAL_SERVER_ERROR)?;
    let events = state.events.clone();
    let status_name = filename.clone();
    let stream = async_stream::stream! {
        let mut file = file;
        let mut buffer = vec![0u8; 65536];
        let mut remaining = size;
        while remaining > 0 {
            let capacity = buffer.len().min(remaining as usize);
            let read = match file.read(&mut buffer[..capacity]).await {
                Ok(read) => read,
                Err(error) => {
                    let _ = events.send(Event::Status(format!("发送中断：{status_name}")));
                    yield Err::<Bytes, std::io::Error>(error);
                    return;
                }
            };
            if read == 0 {
                let _ = events.send(Event::Status(format!("发送中断：{status_name}")));
                yield Err::<Bytes, std::io::Error>(std::io::Error::other("文件在传输时发生变化"));
                return;
            }
            remaining -= read as u64;
            yield Ok::<Bytes, std::io::Error>(Bytes::copy_from_slice(&buffer[..read]));
        }
        let _ = events.send(Event::Status(format!("已向手机发送：{status_name}")));
    };
    let mut response = Response::new(Body::from_stream(stream));
    *response.status_mut() = StatusCode::OK;
    response.headers_mut().insert(
        header::CONTENT_TYPE,
        HeaderValue::from_static("application/octet-stream"),
    );
    response
        .headers_mut()
        .insert(header::CONTENT_LENGTH, HeaderValue::from(size));
    response
        .headers_mut()
        .insert(header::CONTENT_DISPOSITION, disposition);
    Ok(response)
}

fn authorize(code: &str, headers: &HeaderMap) -> Result<(), StatusCode> {
    let provided = headers
        .get("X-LFS-Code")
        .and_then(|value| value.to_str().ok())
        .unwrap_or_default()
        .as_bytes();
    if bool::from(code.as_bytes().ct_eq(provided)) {
        Ok(())
    } else {
        Err(StatusCode::FORBIDDEN)
    }
}

fn listen_for_peers(
    udp: Arc<UdpSocket>,
    peers: SharedPeers,
    running: Arc<AtomicBool>,
    events: Events,
    own_id: String,
    name: String,
) {
    let mut last_discovery = Instant::now();
    let mut buffer = [0u8; 4096];
    while running.load(Ordering::Relaxed) {
        match udp.recv_from(&mut buffer) {
            Ok((length, address)) => {
                if let SocketAddr::V4(address) = address {
                    if let Some((kind, id, peer_name, port)) = parse_packet(&buffer[..length]) {
                        if id != own_id
                            && is_private_ipv4(*address.ip())
                            && (1024..=u16::MAX).contains(&port)
                        {
                            if let Ok(mut peers) = peers.lock() {
                                peers.insert(
                                    id,
                                    Peer {
                                        name: peer_name,
                                        ip: address.ip().to_string(),
                                        port,
                                        seen: Instant::now(),
                                    },
                                );
                            }
                            if kind == 'Q' {
                                let answer =
                                    format!("LFS1|A|{}|{}|{HTTP_PORT}", own_id, form_encode(&name));
                                if let Err(error) =
                                    udp.send_to(answer.as_bytes(), (*address.ip(), UDP_PORT))
                                {
                                    let _ = events
                                        .send(Event::Status(format!("发送设备响应失败：{error}")));
                                }
                            }
                        }
                    }
                }
            }
            Err(error)
                if matches!(
                    error.kind(),
                    std::io::ErrorKind::WouldBlock
                        | std::io::ErrorKind::TimedOut
                        | std::io::ErrorKind::Interrupted
                ) => {}
            Err(error) => {
                if running.load(Ordering::Relaxed) {
                    let _ = events.send(Event::Status(format!("UDP 监听错误：{error}")));
                }
            }
        }
        if last_discovery.elapsed() >= Duration::from_secs(4) {
            last_discovery = Instant::now();
            if running.load(Ordering::Relaxed) {
                let packet = format!("LFS1|Q|{own_id}|{}|{HTTP_PORT}", form_encode(&name));
                if let Err(error) = udp.send_to(packet.as_bytes(), (Ipv4Addr::BROADCAST, UDP_PORT))
                {
                    let _ = events.send(Event::Status(format!("发送设备发现广播失败：{error}")));
                }
            }
            if let Ok(mut peers) = peers.lock() {
                peers.retain(|_, peer| {
                    last_discovery.duration_since(peer.seen) <= Duration::from_secs(20)
                });
            }
        }
    }
}

fn parse_packet(packet: &[u8]) -> Option<(char, String, String, u16)> {
    let text = std::str::from_utf8(packet).ok()?;
    let mut fields = text.splitn(5, '|');
    if fields.next()? != "LFS1" {
        return None;
    }
    let kind = fields.next()?;
    if kind != "Q" && kind != "A" {
        return None;
    }
    let kind = kind.chars().next()?;
    let id = fields.next()?.to_owned();
    let name = form_decode(fields.next()?);
    let port = fields.next()?.parse().ok()?;
    Some((kind, id, name, port))
}

fn form_encode(value: &str) -> String {
    let mut encoded = String::new();
    for byte in value.bytes() {
        match byte {
            b'A'..=b'Z' | b'a'..=b'z' | b'0'..=b'9' | b'-' | b'_' | b'.' | b'~' => {
                encoded.push(byte as char)
            }
            b' ' => encoded.push('+'),
            _ => encoded.push_str(&format!("%{byte:02X}")),
        }
    }
    encoded
}

fn form_decode(value: &str) -> String {
    let value = value.replace('+', " ");
    percent_decode_str(&value).decode_utf8_lossy().into_owned()
}

fn is_private_ipv4(ip: Ipv4Addr) -> bool {
    let [a, b, _, _] = ip.octets();
    a == 10 || (a == 172 && (16..=31).contains(&b)) || (a == 192 && b == 168)
}

fn private_ip(value: &str) -> Result<Ipv4Addr, String> {
    let ip: Ipv4Addr = value
        .parse()
        .map_err(|_| "请输入局域网 IPv4 地址".to_owned())?;
    if !is_private_ipv4(ip) {
        return Err("请输入局域网 IPv4 地址".to_owned());
    }
    Ok(ip)
}

fn checked_response(
    response: reqwest::blocking::Response,
) -> Result<reqwest::blocking::Response, String> {
    if response.status().as_u16() == 403 {
        return Err("HTTP 403：访问码不一致".to_owned());
    }
    if !response.status().is_success() {
        return Err(http_error(response.status().as_u16()));
    }
    Ok(response)
}

fn http_error(status: u16) -> String {
    if status == 403 {
        format!("HTTP {status}：访问码不一致")
    } else {
        format!("HTTP {status}")
    }
}

fn local_ip() -> String {
    match UdpSocket::bind(("0.0.0.0", 0)).and_then(|socket| {
        socket.connect(("192.0.2.1", 9))?;
        socket.local_addr()
    }) {
        Ok(address) => address.ip().to_string(),
        Err(_) => "未知（请运行 ipconfig 查看）".to_owned(),
    }
}

struct LanFileShareApp {
    service: Option<Service>,
    name: String,
    code: String,
    ip: String,
    status: String,
    error: Option<String>,
    events: Events,
    receiver: Receiver<Event>,
    tab: usize,
    peers: Vec<Peer>,
    selected_peer: Option<usize>,
    remote_files: Vec<RemoteFile>,
    selected_file: Option<usize>,
    target: Option<(String, u16)>,
    shared_ids: Vec<String>,
    selected_shared: Option<usize>,
    busy: bool,
    progress: f32,
    progress_text: String,
}

impl LanFileShareApp {
    fn new() -> Self {
        let (events, receiver) = mpsc::channel();
        Self {
            service: None,
            name: std::env::var("COMPUTERNAME").unwrap_or_else(|_| "PC".to_owned()),
            code: String::new(),
            ip: String::new(),
            status: "请输入与手机相同的访问码，然后启动服务".to_owned(),
            error: None,
            events,
            receiver,
            tab: 0,
            peers: Vec::new(),
            selected_peer: None,
            remote_files: Vec::new(),
            selected_file: None,
            target: None,
            shared_ids: Vec::new(),
            selected_shared: None,
            busy: false,
            progress: 0.0,
            progress_text: String::new(),
        }
    }

    fn start(&mut self) {
        if self.service.is_some() {
            return;
        }
        if self.code.is_empty() || !self.code.bytes().all(|byte| (33..=126).contains(&byte)) {
            self.error = Some("请输入非空英文或数字访问码，不能有空格".to_owned());
            return;
        }
        match Service::start(
            if self.name.is_empty() {
                "PC".to_owned()
            } else {
                self.name.clone()
            },
            self.code.clone(),
            self.events.clone(),
        ) {
            Ok(service) => {
                self.service = Some(service);
                self.status = "服务已启动；如防火墙询问，请仅允许专用网络".to_owned();
            }
            Err(error) => self.error = Some(error),
        }
    }

    fn start_task<F>(&mut self, task: F)
    where
        F: FnOnce() -> Result<(), String> + Send + 'static,
    {
        if self.busy {
            self.error = Some("当前任务尚未完成".to_owned());
            return;
        }
        self.busy = true;
        let events = self.events.clone();
        let spawn = thread::Builder::new()
            .name("lan-fileshare-task".to_owned())
            .spawn(move || {
                if let Err(error) = task() {
                    let _ = events.send(Event::Error(error));
                }
                let _ = events.send(Event::Done);
            });
        if let Err(error) = spawn {
            self.busy = false;
            self.error = Some(format!("无法启动后台任务：{error}"));
        }
    }

    fn fetch_files(&mut self, ip: String, port: u16) {
        let Some(service) = self.service.as_ref() else {
            self.error = Some("请先启动服务".to_owned());
            return;
        };
        let service = ServiceClient::from(service);
        let events = self.events.clone();
        self.start_task(move || {
            let files = service.remote_files(&ip, port)?;
            let _ = events.send(Event::Files { ip, port, files });
            Ok(())
        });
    }

    fn handle_events(&mut self) {
        while let Ok(event) = self.receiver.try_recv() {
            match event {
                Event::Status(status) => self.status = status,
                Event::Error(error) => {
                    self.status = error.clone();
                    self.error = Some(error);
                }
                Event::Files { ip, port, files } => {
                    self.status = format!("已读取 {ip} 的 {} 个文件", files.len());
                    self.target = Some((ip, port));
                    self.remote_files = files;
                    self.selected_file = None;
                }
                Event::Progress(downloaded, expected) => {
                    self.progress = if expected > 0 {
                        downloaded as f32 / expected as f32
                    } else {
                        0.0
                    };
                    self.progress_text = format!(
                        "下载中：{} / {} 字节",
                        format_number(downloaded),
                        format_number(expected)
                    );
                    self.status.clone_from(&self.progress_text);
                }
                Event::Done => self.busy = false,
            }
        }
    }

    fn refresh_peers(&mut self) {
        if let Some(service) = &self.service {
            service.discover();
        } else {
            self.error = Some("请先启动服务".to_owned());
        }
    }

    fn add_files(&mut self) {
        if self.service.is_none() {
            self.error = Some("请先启动服务".to_owned());
            return;
        }
        if let Some(paths) = rfd::FileDialog::new().pick_files() {
            if let Some(service) = &self.service {
                if let Ok(mut files) = service.files.write() {
                    for path in paths {
                        if path.is_file() {
                            files.insert(Uuid::new_v4().simple().to_string(), path);
                        }
                    }
                }
            }
            self.selected_shared = None;
        }
    }

    fn remove_shared(&mut self) {
        let Some(index) = self.selected_shared else {
            return;
        };
        if let Some(service) = &self.service {
            let id = self.shared_ids.get(index).cloned();
            if let (Some(id), Ok(mut files)) = (id, service.files.write()) {
                files.remove(&id);
            }
        }
        self.selected_shared = None;
    }

    fn download_selected(&mut self) {
        if self.busy {
            return;
        }
        let (Some(index), Some((ip, port)), Some(service)) = (
            self.selected_file,
            self.target.clone(),
            self.service.as_ref(),
        ) else {
            return;
        };
        let Some(item) = self.remote_files.get(index).cloned() else {
            return;
        };
        let filename = Path::new(&item.name)
            .file_name()
            .unwrap_or_default()
            .to_string_lossy()
            .into_owned();
        let Some(destination) = rfd::FileDialog::new()
            .set_file_name(if filename.is_empty() {
                "download"
            } else {
                &filename
            })
            .save_file()
        else {
            return;
        };
        let service = ServiceClient::from(service);
        let events = self.events.clone();
        let status_events = events.clone();
        self.progress = 0.0;
        self.progress_text.clear();
        self.start_task(move || {
            service.download(&ip, port, &item, &destination, &events)?;
            let _ = status_events.send(Event::Status(format!(
                "下载完成：{}",
                destination.display()
            )));
            Ok(())
        });
    }
}

struct ServiceClient {
    code: String,
}

impl From<&Service> for ServiceClient {
    fn from(service: &Service) -> Self {
        Self {
            code: service.code.clone(),
        }
    }
}

impl ServiceClient {
    fn remote_files(&self, ip: &str, port: u16) -> Result<Vec<RemoteFile>, String> {
        let ip = private_ip(ip)?;
        let response = Client::builder()
            .timeout(HTTP_TIMEOUT)
            .build()
            .map_err(|e| e.to_string())?
            .get(format!("http://{ip}:{port}/files"))
            .header("X-LFS-Code", &self.code)
            .send()
            .map_err(|e| e.to_string())?;
        let response = checked_response(response)?;
        let mut bytes = Vec::new();
        response
            .take(MAX_FILE_LIST_BYTES as u64 + 1)
            .read_to_end(&mut bytes)
            .map_err(|e| format!("读取文件列表失败：{e}"))?;
        if bytes.len() > MAX_FILE_LIST_BYTES {
            return Err("文件列表超过 4 MiB 限制".to_owned());
        }
        serde_json::from_slice(&bytes).map_err(|e| format!("文件列表格式错误：{e}"))
    }

    fn download(
        &self,
        ip: &str,
        port: u16,
        item: &RemoteFile,
        destination: &Path,
        events: &Events,
    ) -> Result<(), String> {
        let ip = private_ip(ip)?;
        let encoded_id = utf8_percent_encode(&item.id, CONTENT_DISPOSITION_SET);
        let mut response = Client::builder()
            .timeout(HTTP_TIMEOUT)
            .build()
            .map_err(|e| e.to_string())?
            .get(format!("http://{ip}:{port}/download/{encoded_id}"))
            .header("X-LFS-Code", &self.code)
            .send()
            .map_err(|e| e.to_string())?;
        if !response.status().is_success() {
            return Err(http_error(response.status().as_u16()));
        }
        let expected = response.content_length().unwrap_or(item.size);
        if expected != item.size {
            return Err("文件大小已变化，请刷新列表".to_owned());
        }
        let mut temporary =
            NamedTempFile::new_in(destination.parent().unwrap_or_else(|| Path::new(".")))
                .map_err(|e| format!("无法创建临时下载文件：{e}"))?;
        let mut downloaded = 0u64;
        let mut buffer = [0u8; 65536];
        loop {
            let count = response
                .read(&mut buffer)
                .map_err(|e| format!("下载失败：{e}"))?;
            if count == 0 {
                break;
            }
            temporary
                .write_all(&buffer[..count])
                .map_err(|e| format!("写入下载文件失败：{e}"))?;
            downloaded += count as u64;
            let _ = events.send(Event::Progress(downloaded, expected));
        }
        if downloaded != expected {
            return Err("下载不完整".to_owned());
        }
        temporary
            .persist(destination)
            .map_err(|e| format!("保存下载文件失败：{}", e.error))?;
        Ok(())
    }
}

impl eframe::App for LanFileShareApp {
    fn update(&mut self, context: &egui::Context, _frame: &mut eframe::Frame) {
        self.handle_events();
        if let Some(service) = &self.service {
            let peers = service.peer_list();
            if peers
                .iter()
                .map(|peer| (&peer.name, &peer.ip, peer.port))
                .ne(self
                    .peers
                    .iter()
                    .map(|peer| (&peer.name, &peer.ip, peer.port)))
            {
                self.peers = peers;
                self.selected_peer = None;
            }
        }

        egui::CentralPanel::default().show(context, |ui| {
            ui.horizontal(|ui| {
                ui.label("设备名称");
                ui.add(egui::TextEdit::singleline(&mut self.name).desired_width(140.0));
                ui.label("访问码");
                ui.add(
                    egui::TextEdit::singleline(&mut self.code)
                        .password(true)
                        .desired_width(130.0),
                );
                if ui
                    .add_enabled(self.service.is_none(), egui::Button::new("启动服务"))
                    .clicked()
                {
                    self.start();
                }
            });
            ui.label(format!("本机 IP：{}    UDP 3333 / HTTP 8080", local_ip()));
            ui.separator();

            ui.horizontal(|ui| {
                ui.selectable_value(&mut self.tab, 0, "在线设备 / 下载");
                ui.selectable_value(&mut self.tab, 1, "我的共享");
            });
            ui.separator();

            if self.tab == 0 {
                self.online_tab(ui);
            } else {
                self.shared_tab(ui);
            }

            ui.separator();
            if self.error.is_some() {
                ui.colored_label(egui::Color32::LIGHT_RED, &self.status);
            } else {
                ui.label(&self.status);
            }
            if self.busy || self.progress > 0.0 {
                ui.add(egui::ProgressBar::new(self.progress).text(&self.progress_text));
            }
        });

        if let Some(error) = self.error.clone() {
            egui::Window::new("提示")
                .collapsible(false)
                .resizable(false)
                .show(context, |ui| {
                    ui.label(error);
                    if ui.button("确定").clicked() {
                        self.error = None;
                    }
                });
        }
        context.request_repaint_after(Duration::from_millis(250));
    }
}

impl LanFileShareApp {
    fn online_tab(&mut self, ui: &mut egui::Ui) {
        ui.horizontal(|ui| {
            if ui.button("刷新设备").clicked() {
                self.refresh_peers();
            }
            ui.add(egui::TextEdit::singleline(&mut self.ip).desired_width(150.0));
            if ui.button("手动连接 IP").clicked() {
                match private_ip(self.ip.trim()) {
                    Ok(ip) => self.fetch_files(ip.to_string(), HTTP_PORT),
                    Err(error) => self.error = Some(error),
                }
            }
        });
        ui.label("在线设备");
        egui::ScrollArea::vertical()
            .max_height(130.0)
            .show(ui, |ui| {
                for (index, peer) in self.peers.iter().enumerate() {
                    let label = format!("{}   {}:{}", peer.name, peer.ip, peer.port);
                    if ui
                        .selectable_label(self.selected_peer == Some(index), label)
                        .clicked()
                    {
                        self.selected_peer = Some(index);
                    }
                }
            });
        ui.horizontal(|ui| {
            if ui.button("查看选中设备的文件").clicked() {
                if let Some(peer) = self.selected_peer.and_then(|i| self.peers.get(i)) {
                    self.fetch_files(peer.ip.clone(), peer.port);
                }
            }
            if ui
                .add_enabled(!self.busy, egui::Button::new("下载选中文件"))
                .clicked()
            {
                self.download_selected();
            }
        });
        ui.label("远程文件");
        egui::ScrollArea::vertical()
            .max_height(260.0)
            .show(ui, |ui| {
                for (index, file) in self.remote_files.iter().enumerate() {
                    let label = format!("{}   ({} 字节)", file.name, file.size);
                    if ui
                        .selectable_label(self.selected_file == Some(index), label)
                        .clicked()
                    {
                        self.selected_file = Some(index);
                    }
                }
            });
    }

    fn shared_tab(&mut self, ui: &mut egui::Ui) {
        ui.label("仅共享你主动选择的文件，手机可查看并下载。");
        let rows: Vec<(String, PathBuf)> = self
            .service
            .as_ref()
            .and_then(|service| service.files.read().ok())
            .map(|files| {
                files
                    .iter()
                    .map(|(id, path)| (id.clone(), path.clone()))
                    .collect()
            })
            .unwrap_or_default();
        self.shared_ids = rows.iter().map(|(id, _)| id.clone()).collect();
        egui::ScrollArea::vertical().show(ui, |ui| {
            for (index, (_, path)) in rows.iter().enumerate() {
                if ui
                    .selectable_label(
                        self.selected_shared == Some(index),
                        path.display().to_string(),
                    )
                    .clicked()
                {
                    self.selected_shared = Some(index);
                }
            }
        });
        ui.horizontal(|ui| {
            if ui.button("添加共享文件").clicked() {
                self.add_files();
            }
            if ui.button("取消选中共享").clicked() {
                self.remove_shared();
            }
        });
    }
}

fn format_number(value: u64) -> String {
    let digits = value.to_string();
    let mut output = String::with_capacity(digits.len() + digits.len() / 3);
    for (index, character) in digits.chars().enumerate() {
        if index > 0 && (digits.len() - index) % 3 == 0 {
            output.push(',');
        }
        output.push(character);
    }
    output
}

fn main() -> eframe::Result<()> {
    let options = eframe::NativeOptions {
        viewport: egui::ViewportBuilder::default()
            .with_title("LAN FileShare · 电脑端")
            .with_inner_size([850.0, 640.0])
            .with_min_inner_size([700.0, 500.0]),
        ..Default::default()
    };
    eframe::run_native(
        "LAN FileShare · 电脑端",
        options,
        Box::new(|_creation_context| Ok(Box::new(LanFileShareApp::new()))),
    )
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn private_ip_accepts_only_supported_lan_ranges() {
        for address in ["10.0.0.1", "172.16.0.1", "172.31.255.254", "192.168.1.5"] {
            assert!(private_ip(address).is_ok(), "{address}");
        }
        for address in ["172.15.0.1", "172.32.0.1", "192.167.1.5", "8.8.8.8"] {
            assert!(private_ip(address).is_err(), "{address}");
        }
    }

    #[test]
    fn discovery_packet_round_trips_form_encoded_names() {
        let packet = format!("LFS1|Q|device-id|{}|3333", form_encode("Office PC+台"));
        assert_eq!(
            parse_packet(packet.as_bytes()),
            Some(('Q', "device-id".to_owned(), "Office PC+台".to_owned(), 3333))
        );
        assert!(parse_packet(b"LFS1|QUERY|id|name|3333").is_none());
    }

    #[test]
    fn form_encoding_matches_python_quote_plus_for_reserved_characters() {
        assert_eq!(form_encode("a b+c/~"), "a+b%2Bc%2F~");
        assert_eq!(form_decode("a+b%2Bc%2F~"), "a b+c/~");
    }

    #[test]
    fn content_disposition_escapes_header_delimiters() {
        let encoded =
            utf8_percent_encode("report' (final).txt", CONTENT_DISPOSITION_SET).to_string();
        assert_eq!(encoded, "report%27%20%28final%29.txt");
    }
}
