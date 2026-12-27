// Minimal native Win32 interface; no webview, shell, Python source execution,
// or third-party GUI dependency. All compilation runs off the UI thread.
use crate::pipeline::{self, Bundle, Outcome, SvgExport};
use std::cell::RefCell;
use std::ffi::{c_void, OsString};
use std::os::windows::ffi::OsStringExt;
use std::path::PathBuf;
use std::ptr::{null, null_mut};
use std::sync::{Arc, atomic::{AtomicBool, Ordering}, mpsc};
use std::thread;

type Handle = *mut c_void;
type Hwnd = Handle;
type Hinstance = Handle;
type Wparam = usize;
type Lparam = isize;
type Lresult = isize;
type Dword = u32;
type Bool = i32;
type WndProc = Option<unsafe extern "system" fn(Hwnd,u32,Wparam,Lparam)->Lresult>;

#[repr(C)]
struct Point { x:i32,y:i32 }
#[repr(C)]
struct Rect { left:i32,top:i32,right:i32,bottom:i32 }
#[repr(C)]
struct Msg { hwnd:Hwnd,message:u32,wparam:Wparam,lparam:Lparam,time:u32,pt:Point,private:u32 }
#[repr(C)]
struct WndClass {
    style:u32,proc:WndProc,cls_extra:i32,wnd_extra:i32,instance:Hinstance,
    icon:Handle,cursor:Handle,background:Handle,menu:*const u16,class:*const u16,
}
#[repr(C)]
struct MinMaxInfo { reserved:Point,max_size:Point,max_pos:Point,min_track:Point,max_track:Point }
#[repr(C)]
struct OpenFileName {
    struct_size:Dword,owner:Hwnd,instance:Hinstance,
    filter:*const u16,custom_filter:*mut u16,max_custom_filter:Dword,filter_index:Dword,
    file:*mut u16,max_file:Dword,file_title:*mut u16,max_file_title:Dword,
    initial_dir:*const u16,title:*const u16,flags:Dword,
    file_offset:u16,file_extension:u16,default_ext:*const u16,custom_data:Lparam,
    hook:*const c_void,template_name:*const u16,reserved:*mut c_void,
    reserved_size:Dword,flags_ex:Dword,
}

#[link(name="kernel32")]
extern "system" { fn GetModuleHandleW(module:*const u16)->Hinstance; }
#[link(name="user32")]
extern "system" {
    fn RegisterClassW(class:*const WndClass)->u16;
    fn CreateWindowExW(ex:u32,class:*const u16,title:*const u16,style:u32,x:i32,y:i32,w:i32,h:i32,
        parent:Hwnd,menu:Handle,instance:Hinstance,parameter:*mut c_void)->Hwnd;
    fn DefWindowProcW(hwnd:Hwnd,msg:u32,wparam:Wparam,lparam:Lparam)->Lresult;
    fn DestroyWindow(hwnd:Hwnd)->Bool;
    fn PostQuitMessage(code:i32);
    fn GetMessageW(msg:*mut Msg,hwnd:Hwnd,min:u32,max:u32)->Bool;
    fn TranslateMessage(msg:*const Msg)->Bool;
    fn DispatchMessageW(msg:*const Msg)->Lresult;
    fn ShowWindow(hwnd:Hwnd,command:i32)->Bool;
    fn UpdateWindow(hwnd:Hwnd)->Bool;
    fn LoadCursorW(instance:Hinstance,name:*const u16)->Handle;
    fn LoadIconW(instance:Hinstance,name:*const u16)->Handle;
    fn SendMessageW(hwnd:Hwnd,msg:u32,wparam:Wparam,lparam:Lparam)->Lresult;
    fn SetWindowTextW(hwnd:Hwnd,text:*const u16)->Bool;
    fn GetClientRect(hwnd:Hwnd,rect:*mut Rect)->Bool;
    fn MoveWindow(hwnd:Hwnd,x:i32,y:i32,w:i32,h:i32,repaint:Bool)->Bool;
    fn EnableWindow(hwnd:Hwnd,enabled:Bool)->Bool;
    fn SetFocus(hwnd:Hwnd)->Hwnd;
    fn SetWindowLongPtrW(hwnd:Hwnd,index:i32,value:isize)->isize;
    fn GetWindowLongPtrW(hwnd:Hwnd,index:i32)->isize;
    fn SetTimer(hwnd:Hwnd,id:usize,millis:u32,callback:*const c_void)->usize;
    fn KillTimer(hwnd:Hwnd,id:usize)->Bool;
    fn MessageBoxW(hwnd:Hwnd,text:*const u16,caption:*const u16,kind:u32)->i32;
    fn IsDialogMessageW(hwnd:Hwnd,msg:*mut Msg)->Bool;
}
#[link(name="gdi32")]
extern "system" { fn GetStockObject(index:i32)->Handle; }
#[link(name="comdlg32")]
extern "system" {
    fn GetOpenFileNameW(ofn:*mut OpenFileName)->Bool;
    fn GetSaveFileNameW(ofn:*mut OpenFileName)->Bool;
    fn CommDlgExtendedError()->Dword;
}

const WS_CHILD:u32=0x40000000;
const WS_VISIBLE:u32=0x10000000;
const WS_TABSTOP:u32=0x00010000;
const WS_BORDER:u32=0x00800000;
const WS_VSCROLL:u32=0x00200000;
const ES_READONLY:u32=0x0800;
const ES_AUTOHSCROLL:u32=0x0080;
const ES_AUTOVSCROLL:u32=0x0040;
const ES_MULTILINE:u32=0x0004;
const WM_COMMAND:u32=0x0111;
const WM_TIMER:u32=0x0113;
const WM_SIZE:u32=0x0005;
const WM_DESTROY:u32=0x0002;
const WM_CLOSE:u32=0x0010;
const WM_GETMINMAXINFO:u32=0x0024;
const GWLP_USERDATA:i32=-21;
const OPEN_ID:usize=101;
const RUN_ID:usize=102;
const CANCEL_ID:usize=103;
const SAVE_ID:usize=108;
const TIMER_ID:usize=1;
const CAPTION:&str="Py2Rust — запуск Python на Rust";

fn wide(s:&str)->Vec<u16> { s.encode_utf16().chain([0]).collect() }
unsafe fn set_text(hwnd:Hwnd,text:&str) {
    // Embedded NUL from program stdout must not truncate the edit control.
    let text=text.replace('\0',"�");
    SetWindowTextW(hwnd,wide(&text).as_ptr());
}
unsafe fn popup(hwnd:Hwnd,text:&str) {
    MessageBoxW(hwnd,wide(text).as_ptr(),wide(CAPTION).as_ptr(),0x10);
}
unsafe fn control(instance:Hinstance,parent:Hwnd,class:&str,title:&str,id:usize,style:u32,ex:u32)->Hwnd {
    let child=CreateWindowExW(ex,wide(class).as_ptr(),wide(title).as_ptr(),
        style|WS_CHILD|WS_VISIBLE,0,0,10,10,parent,id as Handle,instance,null_mut());
    if !child.is_null() {
        let font=GetStockObject(17); // DEFAULT_GUI_FONT
        SendMessageW(child,0x0030,font as usize,1); // WM_SETFONT
    }
    child
}

enum WorkerEvent {
    Phase(&'static str),
    Done(Outcome),
}
struct Work {
    receiver:mpsc::Receiver<WorkerEvent>,
    cancel:Arc<AtomicBool>,
}
struct State {
    bundle:Option<Bundle>,
    setup_error:Option<String>,
    source:Option<PathBuf>,
    svg:Option<SvgExport>,
    work:Option<Work>,
    closing:bool,
    open:Hwnd,run:Hwnd,cancel:Hwnd,save:Hwnd,path:Hwnd,status:Hwnd,hint:Hwnd,output:Hwnd,
}

impl State {
    unsafe fn layout(&self,window:Hwnd) {
        let mut r=Rect {left:0,top:0,right:0,bottom:0};
        if GetClientRect(window,&mut r)==0 {return;}
        let width=(r.right-r.left).max(0);
        let height=(r.bottom-r.top).max(0);
        let inner=(width-24).max(0);
        MoveWindow(self.hint,12,10,inner,42,1);
        MoveWindow(self.open,12,59,132,34,1);
        MoveWindow(self.run,152,59,132,34,1);
        MoveWindow(self.cancel,292,59,132,34,1);
        MoveWindow(self.save,432,59,190,34,1);
        MoveWindow(self.path,12,103,inner,28,1);
        MoveWindow(self.status,12,143,inner,26,1);
        MoveWindow(self.output,12,176,inner,(height-188).max(0),1);
    }
    unsafe fn buttons(&self) {
        let busy=self.work.is_some();
        let working=self.bundle.is_some();
        EnableWindow(self.open,(!busy && !self.closing && working) as i32);
        EnableWindow(self.run,(!busy && !self.closing && working && self.source.is_some()) as i32);
        EnableWindow(self.cancel,(busy && !self.closing) as i32);
        EnableWindow(self.save,(!busy && !self.closing && self.svg.is_some()) as i32);
    }
    unsafe fn choose(&mut self,window:Hwnd) {
        if self.work.is_some() || self.closing || self.bundle.is_none() {return;}
        let mut filename=vec![0u16;32768];
        let filter:Vec<u16>="Python (*.py)\0*.py\0\0".encode_utf16().collect();
        let title=wide("Выбери файл Python");
        let default_ext=wide("py");
        let mut dialog:OpenFileName=std::mem::zeroed();
        dialog.struct_size=std::mem::size_of::<OpenFileName>() as u32;
        dialog.owner=window;dialog.filter=filter.as_ptr();
        dialog.filter_index=1;dialog.file=filename.as_mut_ptr();
        dialog.max_file=filename.len() as u32;dialog.title=title.as_ptr();dialog.default_ext=default_ext.as_ptr();
        // FILEMUSTEXIST | PATHMUSTEXIST | NOCHANGEDIR | EXPLORER |
        // HIDEREADONLY | DONTADDTORECENT.
        dialog.flags=0x1000|0x0800|0x0008|0x0008_0000|0x0004|0x0200_0000;
        if GetOpenFileNameW(&mut dialog)!=0 {
            let count=filename.iter().position(|&x|x==0).unwrap_or(filename.len());
            let path=PathBuf::from(OsString::from_wide(&filename[..count]));
            set_text(self.path,&path.to_string_lossy());
            self.source=Some(path);
            self.svg=None;
            set_text(self.status,"Файл выбран. Нажми «Запустить».");
            set_text(self.output,"");
            self.buttons();
            SetFocus(self.run);
        } else {
            let e=CommDlgExtendedError();
            if e!=0 { popup(window,&format!("Не удалось открыть диалог выбора файла (0x{e:x}).")); }
        }
    }
    unsafe fn save_svg(&mut self,window:Hwnd) {
        if self.work.is_some() || self.closing {return;}
        let Some(svg)=self.svg.as_ref() else {return;};
        let mut filename=vec![0u16;32768];
        let suggested=wide("out.svg");filename[..suggested.len()].copy_from_slice(&suggested);
        let filter:Vec<u16>="График SVG (*.svg)\0*.svg\0\0".encode_utf16().collect();
        let title=wide("Сохранить график SVG в новый файл");
        let default_ext=wide("svg");
        let mut dialog:OpenFileName=std::mem::zeroed();
        dialog.struct_size=std::mem::size_of::<OpenFileName>() as u32;
        dialog.owner=window;dialog.filter=filter.as_ptr();dialog.filter_index=1;
        dialog.file=filename.as_mut_ptr();dialog.max_file=filename.len() as u32;
        dialog.title=title.as_ptr();dialog.default_ext=default_ext.as_ptr();
        // PATHMUSTEXIST | NOCHANGEDIR | EXPLORER | HIDEREADONLY |
        // NOTESTFILECREATE | DONTADDTORECENT. Only save_as creates the file,
        // and it does so exclusively; an existing destination is refused.
        dialog.flags=0x0800|0x0008|0x0008_0000|0x0004|0x0001_0000|0x0200_0000;
        if GetSaveFileNameW(&mut dialog)!=0 {
            let count=filename.iter().position(|&x|x==0).unwrap_or(filename.len());
            let path=PathBuf::from(OsString::from_wide(&filename[..count]));
            match svg.save_as(&path) {
                Ok(())=>set_text(self.status,"График сохранён в новый SVG-файл."),
                Err(e) if e.kind()==std::io::ErrorKind::AlreadyExists=>popup(window,"Файл уже существует. Выбери другое имя: перезапись отключена."),
                Err(e)=>popup(window,&format!("Не удалось сохранить график: {e}")),
            }
        } else {
            let e=CommDlgExtendedError();
            if e!=0 {popup(window,&format!("Не удалось открыть диалог сохранения (0x{e:x})."));}
        }
    }
    unsafe fn start(&mut self,window:Hwnd) {
        if self.work.is_some() || self.closing {return;}
        let (Some(bundle),Some(source))=(self.bundle.clone(),self.source.clone()) else {return;};
        // A new attempt invalidates the previous artifact, even if the worker
        // cannot be started or if the new run fails before compilation.
        self.svg=None;
        self.buttons();
        let cancel=Arc::new(AtomicBool::new(false));
        let flag=cancel.clone();
        let (tx,rx)=mpsc::channel();
        let worker=thread::Builder::new().name("aor-runner".into()).spawn(move || {
            // The same exact pipeline is used by --run-file and --self-test.
            let result=pipeline::run_file(&bundle,&source,&[],&flag,|phase| {
                let _=tx.send(WorkerEvent::Phase(phase));
            });
            let _=tx.send(WorkerEvent::Done(result));
        });
        if let Err(e)=worker {
            popup(window,&format!("Не удалось начать компиляцию: {e}"));
            return;
        }
        self.work=Some(Work{receiver:rx,cancel});
        set_text(self.output,"");
        set_text(self.status,"Подготовка исходника…");
        self.buttons();
    }
    unsafe fn stop(&mut self) {
        if let Some(work)=self.work.as_ref() {
            work.cancel.store(true,Ordering::Release);
            self.svg=None;
            EnableWindow(self.cancel,0);
            EnableWindow(self.save,0);
            set_text(self.status,"Остановка и закрытие дочерних процессов…");
        }
    }
    unsafe fn tick(&mut self)->bool {
        loop {
            let event=match self.work.as_ref() {
                Some(work)=>work.receiver.try_recv(),
                None=>return false,
            };
            match event {
                Ok(WorkerEvent::Phase(phase))=>{
                    if !self.work.as_ref().is_some_and(|w|w.cancel.load(Ordering::Acquire)) {
                        set_text(self.status,phase);
                    }
                },
                Ok(WorkerEvent::Done(mut result))=>{
                    let cancelled=self.work.as_ref().is_some_and(|w|w.cancel.load(Ordering::Acquire));
                    self.svg=if result.success() && !cancelled && !self.closing {result.svg.take()} else {None};
                    let mut text=String::from_utf8_lossy(&result.stdout).into_owned();
                    if !result.stderr.is_empty() {
                        if !text.is_empty() && !text.ends_with('\n') {text.push('\n');}
                        if !text.is_empty() {text.push('\n');}
                        text.push_str("Диагностика:\n");
                        text.push_str(&String::from_utf8_lossy(&result.stderr));
                    }
                    if text.is_empty() {
                        text.push_str(if result.success() {"(Программа ничего не вывела.)"} else {"(Программа завершилась с ошибкой.)"});
                    }
                    if self.svg.is_some() {
                        if !text.ends_with('\n') {text.push('\n');}
                        text.push_str("График готов. Нажми «Сохранить SVG…», чтобы сохранить его в новый файл.\n");
                    }
                    // Windows edit control expects CRLF for line breaks.
                    text=text.replace("\r\n","\n").replace('\n',"\r\n");
                    set_text(self.output,&text);
                    set_text(self.status,&if cancelled {"Запуск отменён. График не сохранён.".to_owned()} else if self.svg.is_some() {"Готово: график можно сохранить как SVG.".to_owned()} else if result.success() {"Готово: скомпилировано и выполнено в Rust.".to_owned()} else {
                        format!("Запуск завершён с ошибкой (код {}). См. диагностику.",result.code)
                    });
                    self.work=None;
                    self.buttons();
                    if self.closing {return true;}
                    return false;
                },
                Err(mpsc::TryRecvError::Empty)=>return false,
                Err(mpsc::TryRecvError::Disconnected)=>{
                    self.work=None;
                    self.svg=None;
                    set_text(self.status,"Рабочий поток остановился неожиданно.");
                    self.buttons();
                    return self.closing;
                },
            }
        }
    }
}

unsafe extern "system" fn wnd_proc(window:Hwnd,msg:u32,wparam:Wparam,lparam:Lparam)->Lresult {
    if msg==WM_GETMINMAXINFO && lparam!=0 {
        let info=&mut *(lparam as *mut MinMaxInfo);
        info.min_track=Point{x:680,y:460};
        return 0;
    }
    let pointer=GetWindowLongPtrW(window,GWLP_USERDATA) as *const RefCell<State>;
    if msg==WM_DESTROY {
        KillTimer(window,TIMER_ID);
        SetWindowLongPtrW(window,GWLP_USERDATA,0);
        // run() owns the stable Box until its message loop has ended.
        PostQuitMessage(0);
        return 0;
    }
    if pointer.is_null() {return DefWindowProcW(window,msg,wparam,lparam);}
    let cell=&*pointer;
    // Win32 sends synchronous notifications during control updates, and file
    // chooser runs a nested message loop. RefCell guards against reentrant
    // simultaneous mutable access rather than aliasing a raw &mut State.
    match msg {
        WM_SIZE=>{
            if let Ok(state)=cell.try_borrow() {state.layout(window);}
            0
        },
        WM_COMMAND=>{
            if wparam>>16==0 {
                if let Ok(mut state)=cell.try_borrow_mut() {
                    match wparam&0xffff {
                        OPEN_ID=>state.choose(window),
                        RUN_ID=>state.start(window),
                        CANCEL_ID=>state.stop(),
                        SAVE_ID=>state.save_svg(window),
                        _=>{},
                    }
                }
            }
            0
        },
        WM_TIMER if wparam==TIMER_ID=>{
            let close=cell.try_borrow_mut().is_ok_and(|mut state|state.tick());
            if close {DestroyWindow(window);}
            0
        },
        WM_CLOSE=>{
            let close=if let Ok(mut state)=cell.try_borrow_mut() {
                if state.work.is_some() {
                    state.closing=true;state.stop();state.buttons();false
                } else { true }
            } else { false };
            if close {DestroyWindow(window);}
            0
        },
        _=>DefWindowProcW(window,msg,wparam,lparam),
    }
}

pub fn run() {
    unsafe {
        let instance=GetModuleHandleW(null());
        let class_name=wide("AllOnRustPy2RustOneClick");
        let class=WndClass {
            style:3,proc:Some(wnd_proc),cls_extra:0,wnd_extra:0,instance,
            icon:LoadIconW(null_mut(),32512usize as *const u16),
            cursor:LoadCursorW(null_mut(),32512usize as *const u16),
            background:16usize as Handle,menu:null(),class:class_name.as_ptr(),
        };
        if RegisterClassW(&class)==0 {
            popup(null_mut(),"Не удалось создать класс окна Py2Rust.");return;
        }
        let window=CreateWindowExW(0,class_name.as_ptr(),wide(CAPTION).as_ptr(),0x00cf0000,
            i32::MIN,i32::MIN,860,610,null_mut(),null_mut(),instance,null_mut());
        if window.is_null() {popup(null_mut(),"Не удалось создать окно Py2Rust.");return;}
        let (bundle,setup_error)=match Bundle::installed() {
            Ok(b)=>(Some(b),None),
            Err(e)=>(None,Some(format!("Не найдены компоненты установки: {e}"))),
        };
        let open=control(instance,window,"BUTTON","Открыть .py",OPEN_ID,WS_TABSTOP,0);
        let run=control(instance,window,"BUTTON","Запустить",RUN_ID,WS_TABSTOP,0);
        let cancel=control(instance,window,"BUTTON","Остановить",CANCEL_ID,WS_TABSTOP,0);
        let save=control(instance,window,"BUTTON","Сохранить SVG…",SAVE_ID,WS_TABSTOP,0);
        let path=control(instance,window,"EDIT","Файл не выбран",104,WS_BORDER|ES_READONLY|ES_AUTOHSCROLL|WS_TABSTOP,0);
        let status=control(instance,window,"STATIC","Выбери файл Python.",105,0,0);
        let hint=control(instance,window,"STATIC",
            "Переводит поддержанный Python-код в Rust, компилирует и запускает его локально.\r\nИсходник не исполняется Python. График можно сохранить в новый SVG; запуск до 60 секунд.",
            106,0,0);
        let output=control(instance,window,"EDIT","",107,
            WS_BORDER|WS_VSCROLL|WS_TABSTOP|ES_READONLY|ES_MULTILINE|ES_AUTOVSCROLL,0);
        if [open,run,cancel,save,path,status,hint,output].iter().any(|h|h.is_null()) {
            popup(window,"Не удалось создать элементы интерфейса.");
            DestroyWindow(window);
            return;
        }
        SendMessageW(output,0x00c5,8*1024*1024,0); // EM_SETLIMITTEXT
        let state=State{
            bundle,setup_error,source:None,svg:None,work:None,closing:false,
            open,run,cancel,save,path,status,hint,output,
        };
        if let Some(message)=state.setup_error.as_ref() {
            set_text(status,"Ошибка установки.");
            set_text(output,message);
        }
        state.layout(window);state.buttons();
        let state=Box::new(RefCell::new(state));
        let pointer=&*state as *const RefCell<State>;
        SetWindowLongPtrW(window,GWLP_USERDATA,pointer as isize);
        if SetTimer(window,TIMER_ID,100,null())==0 {
            popup(window,"Не удалось запустить обновление интерфейса.");
            DestroyWindow(window);
            return;
        }
        ShowWindow(window,5);UpdateWindow(window);
        let mut msg:Msg=std::mem::zeroed();
        loop {
            let result=GetMessageW(&mut msg,null_mut(),0,0);
            if result<=0 {break;}
            if IsDialogMessageW(window,&mut msg)==0 {
                TranslateMessage(&msg);DispatchMessageW(&msg);
            }
        }
        if let Some(work)=state.borrow().work.as_ref() {
            work.cancel.store(true,Ordering::Release);
        };
    }
}
