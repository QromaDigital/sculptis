// used.exe FUNCS PROGRAM ARGS...: runs a program and says which of the functions at the addresses in FUNCS were used; for tools/hot.py.
#include <windows.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
static unsigned rva[20000]; static unsigned char old[20000], hit[20000]; static int n;
static int cmp(const void*a,const void*b){return *(unsigned*)a<*(unsigned*)b?-1:*(unsigned*)a>*(unsigned*)b;}
int main(int c,char**v){FILE*f=fopen(v[1],"r");while(fscanf(f,"%x",&rva[n])==1)n++;qsort(rva,n,4,cmp);
 char cl[32000]="";for(int i=2;i<c;i++){strcat(cl,"\"");strcat(cl,v[i]);strcat(cl,"\" ");}
 STARTUPINFOA si={sizeof si};PROCESS_INFORMATION pi;if(!CreateProcessA(0,cl,0,0,0,DEBUG_ONLY_THIS_PROCESS,0,0,&si,&pi))return 1;
 char*base=0;DEBUG_EVENT e;int first=1;
 for(;;){WaitForDebugEvent(&e,INFINITE);DWORD how=DBG_CONTINUE;
  if(e.dwDebugEventCode==CREATE_PROCESS_DEBUG_EVENT){base=e.u.CreateProcessInfo.lpBaseOfImage;for(int i=0;i<n;i++){SIZE_T k;ReadProcessMemory(pi.hProcess,base+rva[i],old+i,1,&k);WriteProcessMemory(pi.hProcess,base+rva[i],"\xcc",1,&k);}FlushInstructionCache(pi.hProcess,0,0);}
  else if(e.dwDebugEventCode==EXIT_PROCESS_DEBUG_EVENT)break;
  else if(e.dwDebugEventCode==EXCEPTION_DEBUG_EVENT){how=DBG_EXCEPTION_NOT_HANDLED;EXCEPTION_RECORD*r=&e.u.Exception.ExceptionRecord;
   if(r->ExceptionCode==EXCEPTION_BREAKPOINT){unsigned a=(unsigned)((char*)r->ExceptionAddress-base),*p=bsearch(&a,rva,n,4,cmp);
    if(p){int i=(int)(p-rva);SIZE_T k;WriteProcessMemory(pi.hProcess,base+a,old+i,1,&k);FlushInstructionCache(pi.hProcess,base+a,1);hit[i]=1;
     HANDLE t=OpenThread(THREAD_ALL_ACCESS,0,e.dwThreadId);CONTEXT x;x.ContextFlags=CONTEXT_CONTROL;GetThreadContext(t,&x);x.Rip=(DWORD64)(base+a);SetThreadContext(t,&x);CloseHandle(t);how=DBG_CONTINUE;}
    else if(first){first=0;how=DBG_CONTINUE;}}}
  ContinueDebugEvent(e.dwProcessId,e.dwThreadId,how);}
 for(int i=0;i<n;i++)if(hit[i])fprintf(stderr,"@%x\n",rva[i]);return 0;}
