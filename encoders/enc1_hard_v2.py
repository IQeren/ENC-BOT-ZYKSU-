import os, ast, struct, hashlib, hmac, base64, zlib

HEADER = """# THIS ENCRYPTION BY ZYKSU ENCRYPTION BOT
# @zyksu_encoder_bot
# CHANNEL - @zyskufirst
# CHAT GC - @zyksuchat
# DEVELOPER - @zyksu
"""

BASE_OPS = {
    "LOAD_CONST": 1, "LOAD_NAME": 2, "STORE_NAME": 3, "ADD": 4, "SUB": 5,
    "MUL": 6, "DIV": 7, "MOD": 8, "CALL": 9, "RETURN": 10, "LOAD_ATTR": 12,
    "CMP_EQ": 13, "JUMP_IF": 14, "JUMP": 15, "LOAD_GLOBAL": 16,
    "BUILD_LIST": 18, "BUILD_STR": 19, "POP_TOP": 20, "MAKE_FUNC": 22,
}
SAFE_BUILTINS = {
    "print", "len", "range", "int", "str", "float", "bool", "list", "dict",
    "tuple", "set", "enumerate", "zip", "map", "filter", "sum", "min", "max",
    "abs", "round", "sorted", "reversed", "isinstance", "type", "ord", "chr",
    "input",
}

def dk(pw: bytes, salt: bytes) -> bytes:
    return hashlib.pbkdf2_hmac("sha256", pw, salt, 200000, 32)

def ks(key: bytes, n: int) -> bytes:
    out = b""; c = 0
    while len(out) < n:
        out += hashlib.sha256(key + c.to_bytes(4, "little")).digest()
        c += 1
    return out[:n]

def enc_stream(data: bytes, pw: bytes, salt: bytes) -> bytes:
    k = dk(pw, salt)
    k_s = ks(k, len(data))
    ct = bytes(a ^ b for a, b in zip(data, k_s))
    tag = hmac.new(k, ct, hashlib.sha256).digest()
    return tag + ct

def make_shuffle(seed: int):
    names = list(BASE_OPS.keys())
    vals = list(BASE_OPS.values())
    x = seed & 0xFFFFFFFF
    for i in range(len(vals) - 1, 0, -1):
        x = (1103515245 * x + 12345) & 0x7FFFFFFF
        j = x % (i + 1)
        vals[i], vals[j] = vals[j], vals[i]
    return dict(zip(names, vals))

class Compiler:
    def __init__(self, S):
        self.code = []; self.consts = []; self.S = S

    def add_const(self, v):
        for i, c in enumerate(self.consts):
            if type(c) == type(v) and c == v:
                return i
        self.consts.append(v)
        return len(self.consts) - 1

    def emit(self, name, *args):
        self.code.append((self.S[name], args))

    def _tn(self, t):
        return t.id if isinstance(t, ast.Name) else None

    def ce(self, n):
        if isinstance(n, ast.Constant):
            self.emit("LOAD_CONST", self.add_const(n.value))
        elif isinstance(n, ast.Name):
            self.emit("LOAD_NAME", self.add_const(n.id))
        elif isinstance(n, ast.BinOp):
            self.ce(n.left); self.ce(n.right)
            m = {ast.Add: "ADD", ast.Sub: "SUB", ast.Mult: "MUL",
                 ast.Div: "DIV", ast.Mod: "MOD"}
            if type(n.op) in m: self.emit(m[type(n.op)])
        elif isinstance(n, ast.Call):
            if isinstance(n.func, ast.Name):
                self.emit("LOAD_GLOBAL", self.add_const(n.func.id))
            elif isinstance(n.func, ast.Attribute):
                self.ce(n.func.value)
                self.emit("LOAD_ATTR", self.add_const(n.func.attr))
            for a in n.args: self.ce(a)
            self.emit("CALL", len(n.args))
        elif isinstance(n, ast.Attribute):
            self.ce(n.value); self.emit("LOAD_ATTR", self.add_const(n.attr))
        elif isinstance(n, ast.Compare):
            self.ce(n.left)
            for c in n.comparators:
                self.ce(c); self.emit("CMP_EQ")
        elif isinstance(n, ast.JoinedStr):
            for v in n.values:
                if isinstance(v, ast.Constant): self.ce(v)
                elif isinstance(v, ast.FormattedValue): self.ce(v.value)
            self.emit("BUILD_STR", len(n.values))
        elif isinstance(n, ast.List):
            for e in n.elts: self.ce(e)
            self.emit("BUILD_LIST", len(n.elts))

    def cs(self, n):
        if isinstance(n, ast.Expr):
            self.ce(n.value); self.emit("POP_TOP")
        elif isinstance(n, ast.Assign):
            self.ce(n.value)
            for t in n.targets:
                nm = self._tn(t)
                if nm: self.emit("STORE_NAME", self.add_const(nm))
        elif isinstance(n, ast.If):
            self.ce(n.test)
            jf = len(self.code); self.emit("JUMP_IF", 0)
            for s in n.body: self.cs(s)
            je = len(self.code); self.emit("JUMP", 0)
            self.code[jf] = (self.S["JUMP_IF"], (len(self.code),))
            for s in n.orelse: self.cs(s)
            self.code[je] = (self.S["JUMP"], (len(self.code),))
        elif isinstance(n, ast.FunctionDef):
            fc = Compiler(self.S)
            for a in n.args.args:
                fc.emit("STORE_NAME", fc.add_const(a.arg))
            for s in n.body: fc.cs(s)
            fc.emit("RETURN")
            self.emit("MAKE_FUNC", self.add_const((n.name, fc.serialize())))

    def serialize_code(self):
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
        return bytes(out)

    def serialize_consts(self):
        out = bytearray()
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

ENGINE_SRC = r'''
import zlib, struct, hashlib, hmac, builtins
_SAFE = {SAFE_LIST}
def _make_safe_builtins():
    b = {{}}
    for name in _SAFE:
        if hasattr(builtins, name):
            b[name] = getattr(builtins, name)
    return b
def _dk(pw, salt):
    return hashlib.pbkdf2_hmac("sha256", pw, salt, 200000, 32)
def _ks(k, n):
    o = b""; c = 0
    while len(o) < n:
        o += hashlib.sha256(k + c.to_bytes(4, "little")).digest(); c += 1
    return o[:n]
def _dec(data, pw, salt):
    k = _dk(pw, salt)
    tag, ct = data[:32], data[32:]
    if not hmac.compare_digest(tag, hmac.new(k, ct, hashlib.sha256).digest()):
        raise SystemExit("bad key")
    k_s = _ks(k, len(ct))
    return bytes(a ^ b for a, b in zip(ct, k_s))
def _sh(seed):
    _B = {{
        "LOAD_CONST": 1, "LOAD_NAME": 2, "STORE_NAME": 3, "ADD": 4, "SUB": 5,
        "MUL": 6, "DIV": 7, "MOD": 8, "CALL": 9, "RETURN": 10, "LOAD_ATTR": 12,
        "CMP_EQ": 13, "JUMP_IF": 14, "JUMP": 15, "LOAD_GLOBAL": 16,
        "BUILD_LIST": 18, "BUILD_STR": 19, "POP_TOP": 20, "MAKE_FUNC": 22,
    }}
    names = list(_B.keys()); vals = list(_B.values())
    x = seed & 0xFFFFFFFF
    for i in range(len(vals) - 1, 0, -1):
        x = (1103515245 * x + 12345) & 0x7FFFFFFF
        j = x % (i + 1); vals[i], vals[j] = vals[j], vals[i]
    return dict(zip(names, vals))
def _de_code(b):
    pos = 0
    def u32():
        nonlocal pos
        v = struct.unpack_from("<I", b, pos)[0]; pos += 4; return v
    def i64():
        nonlocal pos
        v = struct.unpack_from("<q", b, pos)[0]; pos += 8; return v
    nc = u32(); code = []
    for _ in range(nc):
        op = b[pos]; pos += 1; na = u32(); args = []
        for _ in range(na):
            t = b[pos]; pos += 1
            if t == 1: args.append(i64())
            elif t == 2:
                ln = u32(); args.append(b[pos:pos+ln].decode("utf-8")); pos += ln
        code.append((op, tuple(args)))
    return code
def _de_consts(b):
    pos = 0
    def u32():
        nonlocal pos
        v = struct.unpack_from("<I", b, pos)[0]; pos += 4; return v
    def i64():
        nonlocal pos
        v = struct.unpack_from("<q", b, pos)[0]; pos += 8; return v
    def f64():
        nonlocal pos
        v = struct.unpack_from("<d", b, pos)[0]; pos += 8; return v
    nk = u32(); consts = []
    for _ in range(nk):
        t = b[pos]; pos += 1
        if t == 0: consts.append(None)
        elif t == 1: consts.append(bool(b[pos])); pos += 1
        elif t == 2: consts.append(i64())
        elif t == 3: consts.append(f64())
        elif t == 4:
            ln = u32(); consts.append(b[pos:pos+ln].decode("utf-8")); pos += ln
        elif t == 5:
            n = u32(); sub = []
            for _ in range(n):
                st = b[pos]; pos += 1
                if st == 1:
                    ln = u32(); sub.append(b[pos:pos+ln].decode("utf-8")); pos += ln
                elif st == 2:
                    ln = u32(); sub.append(b[pos:pos+ln]); pos += ln
            consts.append(tuple(sub))
    return consts
def _run(code, consts, env, S):
    stack = []; ip = 0
    def pop(): return stack.pop() if stack else None
    while ip < len(code):
        op, args = code[ip]; ip += 1
        if op == S["LOAD_CONST"]: stack.append(consts[args[0]])
        elif op == S["LOAD_NAME"]: stack.append(env.get(consts[args[0]], None))
        elif op == S["LOAD_GLOBAL"]:
            nm = consts[args[0]]
            bi = env.get("__builtins__")
            if isinstance(bi, dict) and nm in bi:
                stack.append(bi[nm])
            else:
                stack.append(None)
        elif op == S["STORE_NAME"]: env[consts[args[0]]] = pop()
        elif op == S["ADD"]:
            b_ = pop(); a_ = pop()
            stack.append(a_ + b_ if a_ is not None and b_ is not None else None)
        elif op == S["SUB"]:
            b_ = pop(); a_ = pop()
            stack.append(a_ - b_ if a_ is not None and b_ is not None else None)
        elif op == S["MUL"]:
            b_ = pop(); a_ = pop()
            stack.append(a_ * b_ if a_ is not None and b_ is not None else None)
        elif op == S["DIV"]:
            b_ = pop(); a_ = pop()
            stack.append(a_ / b_ if a_ and b_ else None)
        elif op == S["MOD"]:
            b_ = pop(); a_ = pop()
            stack.append(a_ % b_ if a_ and b_ else None)
        elif op == S["LOAD_ATTR"]:
            obj = pop(); nm = consts[args[0]]
            stack.append(getattr(obj, nm, None))
        elif op == S["CALL"]:
            n = args[0]
            args_ = [pop() for _ in range(n)][::-1]
            fn = pop()
            if fn is None: stack.append(None)
            else:
                try: stack.append(fn(*args_))
                except Exception: stack.append(None)
        elif op == S["CMP_EQ"]:
            b_ = pop(); a_ = pop(); stack.append(a_ == b_)
        elif op == S["JUMP_IF"]:
            tgt = args[0]
            if not pop(): ip = tgt
        elif op == S["JUMP"]: ip = args[0]
        elif op == S["POP_TOP"]: pop()
        elif op == S["RETURN"]: return pop()
        elif op == S["BUILD_LIST"]:
            n = args[0]; lst = [pop() for _ in range(n)][::-1]; stack.append(lst)
        elif op == S["BUILD_STR"]:
            n = args[0]; parts = [pop() for _ in range(n)][::-1]
            stack.append("".join(str(x) for x in parts))
        elif op == S["MAKE_FUNC"]:
            nm, fcode = consts[args[0]]
            fc = _de_code(fcode)
            fs = consts
            def _f(*a, __fc=fc, __fs=fs, __nm=nm):
                e = dict(env); e["__name__"] = "__main__"
                return _run(__fc, __fs, e, S)
            env[nm] = _f
    return None
def execute(payload_b64, consts_b64, pw, salt_p, salt_c):
    raw_p = __import__("base64").b64decode(payload_b64.encode())
    raw_c = __import__("base64").b64decode(consts_b64.encode())
    plain_p = _dec(raw_p, pw, salt_p)
    plain_c = _dec(raw_c, pw, salt_c)
    comp = zlib.decompress(plain_p)
    seed = struct.unpack_from("<I", comp, 0)[0]
    b = comp[4:]
    S = _sh(seed)
    code = _de_code(b)
    consts = _de_consts(zlib.decompress(plain_c))
    safe_bi = _make_safe_builtins()
    env = {{"__name__": "__main__", "__builtins__": safe_bi}}
    _run(code, consts, env, S)
'''

def encode(source: str, password: str):
    pw = password.encode()
    salt_p = os.urandom(16); salt_c = os.urandom(16); salt_e = os.urandom(16)
    seed = int.from_bytes(os.urandom(4), "little")
    shuffle = make_shuffle(seed)
    tree = ast.parse(source)
    comp = Compiler(shuffle)
    for node in tree.body:
        comp.cs(node)
    code_only = comp.serialize_code()
    consts_only = comp.serialize_consts()
    payload_plain = struct.pack("<I", seed) + code_only
    payload_comp = zlib.compress(payload_plain, 9)
    consts_comp = zlib.compress(consts_only, 9)
    payload_enc = enc_stream(payload_comp, pw, salt_p)
    consts_enc = enc_stream(consts_comp, pw, salt_c)
    engine_enc = enc_stream(ENGINE_SRC.encode("utf-8"), pw, salt_e)
    payload_b64 = base64.b64encode(payload_enc).decode()
    consts_b64 = base64.b64encode(consts_enc).decode()
    engine_b64 = base64.b64encode(engine_enc).decode()

    def chunks(s, n=200):
        return ",\n".join(f'    "{s[i:i+n]}"' for i in range(0, len(s), n))

    return f'''{HEADER}
import hashlib, hmac, zlib, struct, getpass, base64, builtins

_PAYLOAD=[
{chunks(payload_b64)}
]
_CONSTS=[
{chunks(consts_b64)}
]
_ENGINE=[
{chunks(engine_b64)}
]
_SALT_P={salt_p!r}
_SALT_C={salt_c!r}
_SALT_E={salt_e!r}

if getpass.getpass.__module__ != "getpass":
    raise SystemExit("tamper detected")

_pw = getpass.getpass("Password: ").encode()
if len(_pw) < 12:
    raise SystemExit("password too short")

def _dk(pw, s): return hashlib.pbkdf2_hmac("sha256", pw, s, 200000, 32)
def _ks(k, n):
    o = b""; c = 0
    while len(o) < n:
        o += hashlib.sha256(k + c.to_bytes(4, "little")).digest(); c += 1
    return o[:n]
def _dec(data, pw, s):
    k = _dk(pw, s); tag, ct = data[:32], data[32:]
    if not hmac.compare_digest(tag, hmac.new(k, ct, hashlib.sha256).digest()):
        raise SystemExit("bad key")
    k_s = _ks(k, len(ct))
    return bytes(a ^ b for a, b in zip(ct, k_s))

_eng = _dec(base64.b64decode("".join(_ENGINE).encode()), _pw, _SALT_E).decode("utf-8")
_g = {{"__name__": "__main__", "__builtins__": __builtins__}}
exec(_eng, _g)
_g["execute"]("".join(_PAYLOAD), "".join(_CONSTS), _pw, _SALT_P, _SALT_C)
'''