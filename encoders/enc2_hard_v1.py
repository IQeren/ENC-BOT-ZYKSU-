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
    "input", "open",
}

def derive_key(pw: bytes, salt: bytes) -> bytes:
    return hashlib.pbkdf2_hmac("sha256", pw, salt, 200000, 32)

def keystream(key: bytes, n: int) -> bytes:
    out = b""; ctr = 0
    while len(out) < n:
        out += hashlib.sha256(key + ctr.to_bytes(4, "little")).digest()
        ctr += 1
    return out[:n]

def enc_stream(data: bytes, pw: bytes, salt: bytes) -> bytes:
    k = derive_key(pw, salt)
    ks = keystream(k, len(data))
    ct = bytes(a ^ b for a, b in zip(data, ks))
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
    def __init__(self, shuffle):
        self.code = []; self.consts = []; self.S = shuffle

    def add_const(self, v):
        for i, c in enumerate(self.consts):
            if type(c) == type(v) and c == v:
                return i
        self.consts.append(v)
        return len(self.consts) - 1

    def emit(self, name, *args):
        self.code.append((self.S[name], args))

    def _tn(self, tgt):
        return tgt.id if isinstance(tgt, ast.Name) else None

    def ce(self, node):
        if isinstance(node, ast.Constant):
            self.emit("LOAD_CONST", self.add_const(node.value))
        elif isinstance(node, ast.Name):
            self.emit("LOAD_NAME", self.add_const(node.id))
        elif isinstance(node, ast.BinOp):
            self.ce(node.left); self.ce(node.right)
            m = {ast.Add: "ADD", ast.Sub: "SUB", ast.Mult: "MUL",
                 ast.Div: "DIV", ast.Mod: "MOD"}
            if type(node.op) in m: self.emit(m[type(node.op)])
        elif isinstance(node, ast.Call):
            if isinstance(node.func, ast.Name):
                self.emit("LOAD_GLOBAL", self.add_const(node.func.id))
            elif isinstance(node.func, ast.Attribute):
                self.ce(node.func.value)
                self.emit("LOAD_ATTR", self.add_const(node.func.attr))
            for a in node.args: self.ce(a)
            self.emit("CALL", len(node.args))
        elif isinstance(node, ast.Attribute):
            self.ce(node.value); self.emit("LOAD_ATTR", self.add_const(node.attr))
        elif isinstance(node, ast.Compare):
            self.ce(node.left)
            for c in node.comparators:
                self.ce(c); self.emit("CMP_EQ")
        elif isinstance(node, ast.JoinedStr):
            for v in node.values:
                if isinstance(v, ast.Constant): self.ce(v)
                elif isinstance(v, ast.FormattedValue): self.ce(v.value)
            self.emit("BUILD_STR", len(node.values))
        elif isinstance(node, ast.List):
            for e in node.elts: self.ce(e)
            self.emit("BUILD_LIST", len(node.elts))

    def cs(self, node):
        if isinstance(node, ast.Expr):
            self.ce(node.value); self.emit("POP_TOP")
        elif isinstance(node, ast.Assign):
            self.ce(node.value)
            for t in node.targets:
                nm = self._tn(t)
                if nm: self.emit("STORE_NAME", self.add_const(nm))
        elif isinstance(node, ast.If):
            self.ce(node.test)
            jf = len(self.code); self.emit("JUMP_IF", 0)
            for s in node.body: self.cs(s)
            je = len(self.code); self.emit("JUMP", 0)
            self.code[jf] = (self.S["JUMP_IF"], (len(self.code),))
            for s in node.orelse: self.cs(s)
            self.code[je] = (self.S["JUMP"], (len(self.code),))
        elif isinstance(node, ast.FunctionDef):
            fc = Compiler(self.S)
            for a in node.args.args:
                fc.emit("STORE_NAME", fc.add_const(a.arg))
            for s in node.body: fc.cs(s)
            fc.emit("RETURN")
            self.emit("MAKE_FUNC", self.add_const((node.name, fc.serialize())))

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

ENGINE = r'''
import zlib, struct, hashlib, hmac
_SAFE = {SAFE_LIST}
def _make_builtins():
    import builtins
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
    ks = _ks(k, len(ct))
    return bytes(a ^ b for a, b in zip(ct, ks))
def _sh(seed):
    _BASE = {{
        "LOAD_CONST": 1, "LOAD_NAME": 2, "STORE_NAME": 3, "ADD": 4, "SUB": 5,
        "MUL": 6, "DIV": 7, "MOD": 8, "CALL": 9, "RETURN": 10, "LOAD_ATTR": 12,
        "CMP_EQ": 13, "JUMP_IF": 14, "JUMP": 15, "LOAD_GLOBAL": 16,
        "BUILD_LIST": 18, "BUILD_STR": 19, "POP_TOP": 20, "MAKE_FUNC": 22,
    }}
    names = list(_BASE.keys()); vals = list(_BASE.values())
    x = seed & 0xFFFFFFFF
    for i in range(len(vals) - 1, 0, -1):
        x = (1103515245 * x + 12345) & 0x7FFFFFFF
        j = x % (i + 1); vals[i], vals[j] = vals[j], vals[i]
    return dict(zip(names, vals))
def _de_consts(b, pos):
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
    return consts, pos
def _de(b):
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
    consts, _ = _de_consts(b, pos)
    return code, consts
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
            fc, fs = _de(fcode)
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
    code, _ = _de(b)
    consts_data = zlib.decompress(plain_c)
    consts, _ = _de_consts(consts_data, 0)
    safe_bi = _make_builtins()
    env = {{"__name__": "__main__", "__builtins__": safe_bi}}
    _run(code, consts, env, S)
'''

def encode(source: str, password: str):
    pw = password.encode()
    salt_p = os.urandom(16); salt_c = os.urandom(16)
    seed = int.from_bytes(os.urandom(4), "little")
    shuffle = make_shuffle(seed)
    tree = ast.parse(source)
    comp = Compiler(shuffle)
    for node in tree.body:
        comp.cs(node)
    code_only = bytearray()
    code_only.extend(struct.pack("<I", len(comp.code)))
    for op, args in comp.code:
        code_only.append(op); code_only.extend(struct.pack("<I", len(args)))
        for a in args:
            if isinstance(a, int):
                code_only.append(1); code_only.extend(struct.pack("<q", a))
            elif isinstance(a, str):
                b = a.encode("utf-8")
                code_only.append(2); code_only.extend(struct.pack("<I", len(b))); code_only.extend(b)
    consts_blob = bytearray()
    consts_blob.extend(struct.pack("<I", len(comp.consts)))
    for c in comp.consts:
        if c is None: consts_blob.append(0)
        elif isinstance(c, bool): consts_blob.append(1); consts_blob.extend(struct.pack("<?", c))
        elif isinstance(c, int): consts_blob.append(2); consts_blob.extend(struct.pack("<q", c))
        elif isinstance(c, float): consts_blob.append(3); consts_blob.extend(struct.pack("<d", c))
        elif isinstance(c, str):
            b = c.encode("utf-8")
            consts_blob.append(4); consts_blob.extend(struct.pack("<I", len(b))); consts_blob.extend(b)
        elif isinstance(c, tuple):
            consts_blob.append(5); consts_blob.extend(struct.pack("<I", len(c)))
            for item in c:
                if isinstance(item, str):
                    b = item.encode("utf-8")
                    consts_blob.append(1); consts_blob.extend(struct.pack("<I", len(b))); consts_blob.extend(b)
                elif isinstance(item, bytes):
                    consts_blob.append(2); consts_blob.extend(struct.pack("<I", len(item))); consts_blob.extend(item)
    payload_plain = struct.pack("<I", seed) + bytes(code_only)
    payload_comp = zlib.compress(payload_plain, 9)
    consts_comp = zlib.compress(bytes(consts_blob), 9)
    payload_enc = enc_stream(payload_comp, pw, salt_p)
    consts_enc = enc_stream(consts_comp, pw, salt_c)
    payload_b64 = base64.b64encode(payload_enc).decode()
    consts_b64 = base64.b64encode(consts_enc).decode()

    safe_list_repr = repr(sorted(SAFE_BUILTINS))
    engine_code = ENGINE.replace("{SAFE_LIST}", safe_list_repr)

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
_SALT_P={salt_p!r}
_SALT_C={salt_c!r}

_gp = getpass.getpass
if _gp.__module__ != "getpass":
    raise SystemExit("getpass tampered")

_pw = getpass.getpass("Password: ").encode()
if len(_pw) < 12:
    raise SystemExit("password too short (min 12)")

_engine_enc = {repr(engine_code)}
_g = {{"__name__": "__main__", "__builtins__": __builtins__}}
exec(_engine_enc, _g)
_g["execute"]("".join(_PAYLOAD), "".join(_CONSTS), _pw, _SALT_P, _SALT_C)
'''