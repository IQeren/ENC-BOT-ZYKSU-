import os, ast, struct, zlib

HEADER = """# THIS ENCRYPTION BY ZYKSU ENCRYPTION BOT
# @zyksu_encoder_bot
# CHANNEL - @zyskufirst
# CHAT GC - @zyksuchat
# DEVELOPER - @zyksu
"""

XOR_KEY = 0x5A
EMOJI_ALPHABET = [
    "\U0001F600","\U0001F601","\U0001F602","\U0001F603",
    "\U0001F604","\U0001F605","\U0001F606","\U0001F609",
    "\U0001F60A","\U0001F60B","\U0001F60C","\U0001F60D",
    "\U0001F60E","\U0001F60F","\U0001F610","\U0001F611",
]

def xor_bytes(data: bytes, key: int) -> bytes:
    return bytes(b ^ (key ^ (i & 7)) for i, b in enumerate(data))

def bytes_to_emoji(data: bytes) -> str:
    out = []
    for b in data:
        out.append(EMOJI_ALPHABET[(b >> 4) & 0xF])
        out.append(EMOJI_ALPHABET[b & 0xF])
    return "".join(out)

class Compiler:
    def __init__(self):
        self.code = []; self.consts = []

    def add_const(self, v):
        for i, c in enumerate(self.consts):
            if type(c) == type(v) and c == v:
                return i
        self.consts.append(v)
        return len(self.consts) - 1

    def emit(self, op, *args):
        self.code.append((op, args))

    def _target_name(self, tgt):
        return tgt.id if isinstance(tgt, ast.Name) else None

    def compile_expr(self, node):
        if isinstance(node, ast.Constant):
            self.emit(1, self.add_const(node.value))
        elif isinstance(node, ast.Name):
            self.emit(2, self.add_const(node.id))
        elif isinstance(node, ast.BinOp):
            self.compile_expr(node.left); self.compile_expr(node.right)
            if isinstance(node.op, ast.Add): self.emit(4)
            elif isinstance(node.op, ast.Sub): self.emit(5)
            elif isinstance(node.op, ast.Mult): self.emit(6)
            elif isinstance(node.op, ast.Div): self.emit(7)
            elif isinstance(node.op, ast.Mod): self.emit(8)
        elif isinstance(node, ast.Call):
            if isinstance(node.func, ast.Name):
                self.emit(16, self.add_const(node.func.id))
            elif isinstance(node.func, ast.Attribute):
                self.compile_expr(node.func.value)
                self.emit(12, self.add_const(node.func.attr))
            for arg in node.args: self.compile_expr(arg)
            self.emit(9, len(node.args))
        elif isinstance(node, ast.Attribute):
            self.compile_expr(node.value)
            self.emit(12, self.add_const(node.attr))
        elif isinstance(node, ast.Compare):
            self.compile_expr(node.left)
            for comp in node.comparators:
                self.compile_expr(comp); self.emit(13)
        elif isinstance(node, ast.JoinedStr):
            for v in node.values:
                if isinstance(v, ast.Constant): self.compile_expr(v)
                elif isinstance(v, ast.FormattedValue): self.compile_expr(v.value)
            self.emit(19, len(node.values))
        elif isinstance(node, ast.List):
            for e in node.elts: self.compile_expr(e)
            self.emit(18, len(node.elts))

    def compile_stmt(self, node):
        if isinstance(node, ast.Expr):
            self.compile_expr(node.value); self.emit(20)
        elif isinstance(node, ast.Assign):
            self.compile_expr(node.value)
            for t in node.targets:
                nm = self._target_name(t)
                if nm is not None: self.emit(3, self.add_const(nm))
        elif isinstance(node, ast.If):
            self.compile_expr(node.test)
            jmp_false = len(self.code); self.emit(14, 0)
            for s in node.body: self.compile_stmt(s)
            jmp_end = len(self.code); self.emit(15, 0)
            self.code[jmp_false] = (14, (len(self.code),))
            for s in node.orelse: self.compile_stmt(s)
            self.code[jmp_end] = (15, (len(self.code),))
        elif isinstance(node, ast.FunctionDef):
            fc = Compiler()
            for a in node.args.args:
                fc.emit(3, fc.add_const(a.arg))
            for s in node.body: fc.compile_stmt(s)
            fc.emit(10)
            self.emit(22, self.add_const((node.name, fc.serialize())))

    def serialize(self):
        out = bytearray()
        out.extend(struct.pack("<I", len(self.code)))
        for op, args in self.code:
            out.append(op); out.extend(struct.pack("<I", len(args)))
            for a in args:
                if isinstance(a, int):
                    out.append(1); out.extend(struct.pack("<q", a))
                elif isinstance(a, str):
                    b = a.encode("utf-8")
                    out.append(2); out.extend(struct.pack("<I", len(b))); out.extend(b)
        out.extend(struct.pack("<I", len(self.consts)))
        for c in self.consts:
            if c is None: out.append(0)
            elif isinstance(c, bool): out.append(1); out.extend(struct.pack("<?", c))
            elif isinstance(c, int): out.append(2); out.extend(struct.pack("<q", c))
            elif isinstance(c, float): out.append(3); out.extend(struct.pack("<d", c))
            elif isinstance(c, str):
                b = c.encode("utf-8")
                out.append(4); out.extend(struct.pack("<I", len(b))); out.extend(b)
            elif isinstance(c, tuple):
                out.append(5); out.extend(struct.pack("<I", len(c)))
                for item in c:
                    if isinstance(item, str):
                        b = item.encode("utf-8")
                        out.append(1); out.extend(struct.pack("<I", len(b))); out.extend(b)
                    elif isinstance(item, bytes):
                        out.append(2); out.extend(struct.pack("<I", len(item))); out.extend(item)
        return bytes(out)

def encode(source_code: str, password=None):
    tree = ast.parse(source_code)
    comp = Compiler()
    for node in tree.body:
        comp.compile_stmt(node)
    bytecode = comp.serialize()
    compressed = zlib.compress(bytecode, 9)
    xored = xor_bytes(compressed, XOR_KEY)
    emoji_blob = bytes_to_emoji(xored)

    chunks = [emoji_blob[i:i+200] for i in range(0, len(emoji_blob), 200)]
    chunk_str = ",\n".join(f'    "{c}"' for c in chunks)

    return f'''{HEADER}
import zlib,struct

_EMOJI=[
{chunk_str}
]
_ALPHA=[
"\\U0001F600","\\U0001F601","\\U0001F602","\\U0001F603",
"\\U0001F604","\\U0001F605","\\U0001F606","\\U0001F609",
"\\U0001F60A","\\U0001F60B","\\U0001F60C","\\U0001F60D",
"\\U0001F60E","\\U0001F60F","\\U0001F610","\\U0001F611",
]
_LOOK={{c:i for i,c in enumerate(_ALPHA)}}
_s=struct
_k=0x5A

def _from_emoji(s):
    nib=[]
    for ch in s:
        if ch in _LOOK:
            nib.append(_LOOK[ch])
    out=bytearray()
    for i in range(0,len(nib)-1,2):
        out.append((nib[i]<<4)|nib[i+1])
    return bytes(out)

_b=_from_emoji("".join(_EMOJI))
_b=bytes(x^(_k^(i&7))for i,x in enumerate(_b))
_b=zlib.decompress(_b)

OP_LOAD_CONST=1;OP_LOAD_NAME=2;OP_STORE_NAME=3;OP_BINARY_ADD=4;OP_BINARY_SUB=5
OP_BINARY_MUL=6;OP_BINARY_DIV=7;OP_BINARY_MOD=8;OP_CALL_FUNC=9;OP_RETURN=10
OP_LOAD_ATTR=12;OP_COMPARE_EQ=13;OP_JUMP_IF=14;OP_JUMP=15
OP_LOAD_GLOBAL=16;OP_BUILD_LIST=18;OP_BUILD_STR=19;OP_POP_TOP=20;OP_MAKE_FUNC=22

def _de(b):
    pos=0
    def u32():
        nonlocal pos
        v=_s.unpack_from("<I",b,pos)[0];pos+=4;return v
    def i64():
        nonlocal pos
        v=_s.unpack_from("<q",b,pos)[0];pos+=8;return v
    def f64():
        nonlocal pos
        v=_s.unpack_from("<d",b,pos)[0];pos+=8;return v
    ncode=u32();code=[]
    for _ in range(ncode):
        op=b[pos];pos+=1
        nargs=u32();args=[]
        for _ in range(nargs):
            t=b[pos];pos+=1
            if t==1: args.append(i64())
            elif t==2:
                ln=u32();args.append(b[pos:pos+ln].decode("utf-8"));pos+=ln
        code.append((op,tuple(args)))
    nconst=u32();consts=[]
    for _ in range(nconst):
        t=b[pos];pos+=1
        if t==0: consts.append(None)
        elif t==1: consts.append(bool(b[pos]));pos+=1
        elif t==2: consts.append(i64())
        elif t==3: consts.append(f64())
        elif t==4:
            ln=u32();consts.append(b[pos:pos+ln].decode("utf-8"));pos+=ln
        elif t==5:
            n=u32();sub=[]
            for _ in range(n):
                st=b[pos];pos+=1
                if st==1:
                    ln=u32();sub.append(b[pos:pos+ln].decode("utf-8"));pos+=ln
                elif st==2:
                    ln=u32();sub.append(b[pos:pos+ln]);pos+=ln
            consts.append(tuple(sub))
    return code,consts

def _run(code,consts,env):
    stack=[];ip=0
    def pop(): return stack.pop() if stack else None
    while ip<len(code):
        op,args=code[ip];ip+=1
        if op==OP_LOAD_CONST: stack.append(consts[args[0]])
        elif op==OP_LOAD_NAME: stack.append(env.get(consts[args[0]],None))
        elif op==OP_LOAD_GLOBAL:
            nm=consts[args[0]];bi=env.get("__builtins__")
            if hasattr(bi,"__dict__") and nm in bi.__dict__: stack.append(bi.__dict__[nm])
            else: stack.append(getattr(bi,nm,None))
        elif op==OP_STORE_NAME: env[consts[args[0]]]=pop()
        elif op==OP_BINARY_ADD:
            b=pop();a=pop();stack.append(a+b if a is not None and b is not None else None)
        elif op==OP_BINARY_SUB:
            b=pop();a=pop();stack.append(a-b if a is not None and b is not None else None)
        elif op==OP_BINARY_MUL:
            b=pop();a=pop();stack.append(a*b if a is not None and b is not None else None)
        elif op==OP_BINARY_DIV:
            b=pop();a=pop();stack.append(a/b if a and b else None)
        elif op==OP_BINARY_MOD:
            b=pop();a=pop();stack.append(a%b if a and b else None)
        elif op==OP_LOAD_ATTR:
            obj=pop();nm=consts[args[0]];stack.append(getattr(obj,nm,None))
        elif op==OP_CALL_FUNC:
            n=args[0];args_=[pop() for _ in range(n)][::-1];fn=pop()
            if fn is None: stack.append(None)
            else:
                try: stack.append(fn(*args_))
                except Exception: stack.append(None)
        elif op==OP_COMPARE_EQ:
            b=pop();a=pop();stack.append(a==b)
        elif op==OP_JUMP_IF:
            tgt=args[0]
            if not pop(): ip=tgt
        elif op==OP_JUMP: ip=args[0]
        elif op==OP_POP_TOP: pop()
        elif op==OP_RETURN: return pop()
        elif op==OP_BUILD_LIST:
            n=args[0];lst=[pop() for _ in range(n)][::-1];stack.append(lst)
        elif op==OP_BUILD_STR:
            n=args[0];parts=[pop() for _ in range(n)][::-1]
            stack.append("".join(str(x) for x in parts))
        elif op==OP_MAKE_FUNC:
            nm,fcode=consts[args[0]]
            fc,fs=_de(fcode)
            def _f(*a,__fc=fc,__fs=fs,__nm=nm):
                e=dict(env);e["__name__"]="__main__"
                return _run(__fc,__fs,e)
            env[nm]=_f
    return None

_c,_cs=_de(_b)
_env={{"__name__":"__main__","__builtins__":__builtins__}}
_run(_c,_cs,_env)
'''