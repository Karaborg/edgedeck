"""AWS plugin: a diagram of VPCs, subnets, EC2 instances, load balancers and the traffic security
groups allow.

Read-only unless the user turns on "Allow actions" (setup["allow_actions"]): only then can it
start, stop, reboot or terminate an instance, and terminating needs the instance id echoed back
as confirmation. For read-only use, give it a user or role with the AWS managed "ReadOnlyAccess"
policy, or the smaller policy in docs/AWS.md. Signature Version 4, standard library only.

Credentials, in the plugin's own data folder (chmod 600, never in exported settings):
  {"mode": "profile", "profile": "default"}                   use ~/.aws/credentials
  {"mode": "keys", "key_id": "...", "secret": "..."}          imported from an access key file
  plus optional "role_arn" (assumed with STS) and "region".
"""
import configparser
import csv
import datetime
import hashlib
import hmac
import io
import json
import os
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET

import store  # the service's own safe file saving (server/store.py)

HOME = os.path.expanduser("~")
REGIONS = ["us-east-1", "us-east-2", "us-west-1", "us-west-2", "ca-central-1", "sa-east-1", "eu-west-1", "eu-west-2",
           "eu-west-3", "eu-central-1", "eu-central-2", "eu-north-1", "eu-south-1", "me-central-1", "il-central-1",
           "ap-south-1", "ap-southeast-1", "ap-southeast-2", "ap-northeast-1", "ap-northeast-2", "ap-northeast-3", "af-south-1"]
_cache = {"key": None, "t": 0, "data": None}
_role = {"key": None, "creds": None, "exp": 0}
_lock = threading.Lock()


# ---------- credentials ----------
def _cred_path(ctx):
    return os.path.join(ctx["data_dir"], "credentials.json")


def _load_setup(ctx):
    return store.read(_cred_path(ctx), None, dict)


def _save_setup(ctx, setup):
    store.write(_cred_path(ctx), setup)


def aws_profiles():
    """Profiles with access keys in ~/.aws/credentials, and their region from ~/.aws/config."""
    creds, conf = configparser.RawConfigParser(), configparser.RawConfigParser()
    creds.read(os.path.join(HOME, ".aws", "credentials"))
    conf.read(os.path.join(HOME, ".aws", "config"))
    out = []
    for name in creds.sections():
        if creds.has_option(name, "aws_access_key_id"):
            sec = "default" if name == "default" else f"profile {name}"
            out.append({"name": name, "region": conf.get(sec, "region", fallback="") if conf.has_section(sec) else ""})
    return out


def parse_key_file(text):
    """An access key file from the AWS console (accessKeys.csv) or a credentials-style INI file."""
    text = text.strip().lstrip("﻿")
    if "aws_access_key_id" in text:
        cp = configparser.RawConfigParser()
        cp.read_string(text if text.startswith("[") else "[default]\n" + text)
        sec = cp.sections()[0]
        return cp.get(sec, "aws_access_key_id").strip(), cp.get(sec, "aws_secret_access_key").strip()
    rows = list(csv.reader(io.StringIO(text)))
    for row in rows:
        cells = [c.strip() for c in row]
        for i, c in enumerate(cells[:-1]):
            if c.startswith(("AKIA", "ASIA")) and len(c) >= 16:
                return c, cells[i + 1]
    raise ValueError("that file doesn't look like an AWS access key file (accessKeys.csv or credentials)")


def _base_creds(setup):
    if setup["mode"] == "profile":
        cp = configparser.RawConfigParser()
        cp.read(os.path.join(HOME, ".aws", "credentials"))
        p = setup.get("profile", "default")
        if not cp.has_section(p):
            raise LookupError(f"AWS profile '{p}' not found in ~/.aws/credentials")
        return {"key_id": cp.get(p, "aws_access_key_id"), "secret": cp.get(p, "aws_secret_access_key"),
                "token": cp.get(p, "aws_session_token", fallback=None)}
    return {"key_id": setup["key_id"], "secret": setup["secret"], "token": None}


def _creds(setup):
    base = _base_creds(setup)
    role = (setup.get("role_arn") or "").strip()
    if not role:
        return base
    key = (base["key_id"], role)
    with _lock:
        if _role["key"] == key and _role["exp"] - time.time() > 300:
            return _role["creds"]
    q = {"Action": "AssumeRole", "Version": "2011-06-15", "RoleArn": role, "RoleSessionName": "edgedeck", "DurationSeconds": "3600"}
    root = _call(base, "sts", "us-east-1", q, host="sts.amazonaws.com")
    c = _find(root, "Credentials")
    creds = {"key_id": _text(c, "AccessKeyId"), "secret": _text(c, "SecretAccessKey"), "token": _text(c, "SessionToken")}
    with _lock:
        _role.update(key=key, creds=creds, exp=time.time() + 3500)
    return creds


# ---------- Signature V4 (query API, GET) ----------
def _sign(key, msg):
    return hmac.new(key, msg.encode(), hashlib.sha256).digest()


def _region(payload, setup):
    """The region becomes part of the address a signed request goes to, so only real ones."""
    region = str(payload.get("region") or setup.get("region") or "us-east-1")
    if region not in REGIONS:
        raise ValueError("unknown region")
    return region


def _call(creds, service, region, params, host=None):
    host = host or f"{service}.{region}.amazonaws.com"
    now = datetime.datetime.now(datetime.timezone.utc)
    amz, day = now.strftime("%Y%m%dT%H%M%SZ"), now.strftime("%Y%m%d")
    query = "&".join(f"{urllib.parse.quote(k, safe='-_.~')}={urllib.parse.quote(str(v), safe='-_.~')}" for k, v in sorted(params.items()))
    headers = {"host": host, "x-amz-date": amz}
    if creds.get("token"):
        headers["x-amz-security-token"] = creds["token"]
    signed = ";".join(sorted(headers))
    canon = "\n".join(["GET", "/", query, "".join(f"{k}:{headers[k]}\n" for k in sorted(headers)), signed,
                       hashlib.sha256(b"").hexdigest()])
    scope = f"{day}/{region}/{service}/aws4_request"
    to_sign = "\n".join(["AWS4-HMAC-SHA256", amz, scope, hashlib.sha256(canon.encode()).hexdigest()])
    k = _sign(_sign(_sign(_sign(("AWS4" + creds["secret"]).encode(), day), region), service), "aws4_request")
    sig = hmac.new(k, to_sign.encode(), hashlib.sha256).hexdigest()
    req = urllib.request.Request(f"https://{host}/?{query}", headers={
        **{k: v for k, v in headers.items() if k != "host"}, "User-Agent": "EdgeDeck-aws",
        "Authorization": f"AWS4-HMAC-SHA256 Credential={creds['key_id']}/{scope}, SignedHeaders={signed}, Signature={sig}"})
    try:
        body = urllib.request.urlopen(req, timeout=15).read()
    except urllib.error.HTTPError as ex:
        err = ex.read().decode(errors="replace")
        code = _between(err, "<Code>", "</Code>") or str(ex.code)
        msg = _between(err, "<Message>", "</Message>") or ""
        raise PermissionError(f"{code}: {msg}" if msg else code) from None
    return _strip(ET.fromstring(body))


def _between(s, a, b):
    i = s.find(a)
    return s[i + len(a):s.find(b, i)] if i >= 0 else ""


def _strip(el):
    for e in el.iter():
        if "}" in e.tag:
            e.tag = e.tag.split("}", 1)[1]
    return el


def _find(el, path):
    return el.find(".//" + path) if el is not None else None


def _text(el, path, default=""):
    f = el.find(path) if el is not None else None
    return f.text if f is not None and f.text is not None else default


def _items(el, path, tag="item"):
    f = el.find(path) if el is not None else None
    return list(f.findall(tag)) if f is not None else []


def _paged(creds, service, region, params, list_path, tag="item", token_tag="nextToken", token_param="NextToken"):
    out, token = [], None
    for _ in range(20):
        p = dict(params)
        if token:
            p[token_param] = token
        root = _call(creds, service, region, p)
        out += _items(root, list_path, tag)
        token = _text(root, ".//" + token_tag) or None
        if not token:
            break
    return out


def _tags(el):
    return {_text(t, "key"): _text(t, "value") for t in _items(el, "tagSet")}


# ---------- read the account ----------
def _ports(perm):
    proto = _text(perm, "ipProtocol")
    if proto == "-1":
        return "all"
    a, b = _text(perm, "fromPort"), _text(perm, "toPort")
    if not a:
        return proto
    return a if a == b else f"{a}-{b}"


def snapshot(setup, region):
    creds = _creds(setup)
    ec2 = lambda action, path, **kw: _paged(creds, "ec2", region, {"Action": action, "Version": "2016-11-15", **kw}, path)
    vpcs = ec2("DescribeVpcs", "vpcSet")
    subnets = ec2("DescribeSubnets", "subnetSet")
    sgs = ec2("DescribeSecurityGroups", "securityGroupInfo")
    reservations = ec2("DescribeInstances", "reservationSet")
    try:
        igws = ec2("DescribeInternetGateways", "internetGatewaySet")
    except PermissionError:
        igws = []
    try:
        lbs = _paged(creds, "elasticloadbalancing", region, {"Action": "DescribeLoadBalancers", "Version": "2015-12-01"},
                     ".//LoadBalancers", tag="member", token_tag="NextMarker", token_param="Marker")
    except PermissionError:
        lbs = []

    instances = []
    for r in reservations:
        for i in _items(r, "instancesSet"):
            state = _text(i, "instanceState/name")
            if state == "terminated":
                continue
            tags = _tags(i)
            instances.append({
                "id": _text(i, "instanceId"), "name": tags.get("Name", ""), "type": _text(i, "instanceType"),
                "state": state, "subnet": _text(i, "subnetId"), "vpc": _text(i, "vpcId"),
                "private_ip": _text(i, "privateIpAddress"), "public_ip": _text(i, "ipAddress"),
                "az": _text(i, "placement/availabilityZone"), "launched": _text(i, "launchTime")[:16].replace("T", " "),
                "platform": _text(i, "platformDetails") or "Linux/UNIX",
                "sgs": [_text(g, "groupId") for g in _items(i, "groupSet")],
            })
    igw_vpcs = {_text(a, "vpcId") for g in igws for a in _items(g, "attachmentSet")}
    sg_info, edges = {}, []
    members = {}
    for inst in instances:
        for g in inst["sgs"]:
            members.setdefault(g, []).append(inst["id"])
    for g in sgs:
        gid = _text(g, "groupId")
        sg_info[gid] = {"id": gid, "name": _text(g, "groupName"), "vpc": _text(g, "vpcId"), "rules": []}
        for perm in _items(g, "ipPermissions"):
            ports = _ports(perm)
            open_world = any(_text(r, "cidrIp") == "0.0.0.0/0" for r in _items(perm, "ipRanges")) or \
                any(_text(r, "cidrIpv6") == "::/0" for r in _items(perm, "ipv6Ranges"))
            sources = [_text(p, "groupId") for p in _items(perm, "groups")]
            cidrs = [_text(r, "cidrIp") for r in _items(perm, "ipRanges")]
            sg_info[gid]["rules"].append({"ports": ports, "from": sources + cidrs})
            for dst in members.get(gid, []):
                if open_world:
                    edges.append({"from": "internet", "to": dst, "ports": ports})
                for src_g in sources:
                    for src in members.get(src_g, []):
                        if src != dst:
                            edges.append({"from": src, "to": dst, "ports": ports})
    # merge parallel edges: one arrow per pair, all their ports
    merged = {}
    for e in edges:
        k = (e["from"], e["to"])
        merged.setdefault(k, set()).add(e["ports"])
    edges = [{"from": a, "to": b, "ports": ", ".join(sorted(p, key=lambda x: (x != "all", len(x), x)))} for (a, b), p in merged.items()]

    vpc_list = []
    for v in vpcs:
        vid = _text(v, "vpcId")
        subs = []
        for s in subnets:
            if _text(s, "vpcId") != vid:
                continue
            sid = _text(s, "subnetId")
            subs.append({"id": sid, "name": _tags(s).get("Name", ""), "cidr": _text(s, "cidrBlock"),
                         "az": _text(s, "availabilityZone"), "public": _text(s, "mapPublicIpOnLaunch") == "true",
                         "instances": [i for i in instances if i["subnet"] == sid]})
        subs.sort(key=lambda s: (s["az"], not s["public"], s["cidr"]))
        vpc_list.append({"id": vid, "name": _tags(v).get("Name", ""), "cidr": _text(v, "cidrBlock"),
                         "default": _text(v, "isDefault") == "true", "internet": vid in igw_vpcs, "subnets": subs})
    lb_list = [{"name": _text(lb, "LoadBalancerName"), "type": _text(lb, "Type"), "scheme": _text(lb, "Scheme"),
                "vpc": _text(lb, "VpcId"), "dns": _text(lb, "DNSName"), "state": _text(lb, "State/Code")} for lb in lbs]
    return {"region": region, "vpcs": vpc_list, "sgs": sg_info, "edges": edges, "lbs": lb_list,
            "counts": {"instances": len(instances), "running": sum(i["state"] == "running" for i in instances)},
            "time": time.strftime("%H:%M:%S")}


def sample():
    """A made-up account, to show what the diagram looks like before connecting."""
    def inst(i, name, t, sub, ip, pub="", state="running", sgs=()):
        return {"id": f"i-0sample{i:05d}", "name": name, "type": t, "state": state, "subnet": sub, "vpc": "vpc-sample",
                "private_ip": ip, "public_ip": pub, "az": "eu-west-1" + sub[-1], "launched": "2026-12-01 09:00",
                "platform": "Linux/UNIX", "sgs": list(sgs)}
    web1, web2 = inst(1, "web-1", "t3.small", "pub-a", "10.0.1.10", "52.18.0.10", sgs=["sg-web"]), inst(2, "web-2", "t3.small", "pub-b", "10.0.2.11", "52.18.0.11", sgs=["sg-web"])
    api1, api2 = inst(3, "api-1", "t3.medium", "priv-a", "10.0.11.20", sgs=["sg-api"]), inst(4, "api-2", "t3.medium", "priv-b", "10.0.12.21", state="stopped", sgs=["sg-api"])
    db = inst(5, "postgres", "r6g.large", "priv-a", "10.0.11.50", sgs=["sg-db"])
    sub = lambda sid, name, cidr, az, pub, insts: {"id": sid, "name": name, "cidr": cidr, "az": az, "public": pub, "instances": insts}
    return {"region": "eu-west-1", "sample": True, "vpcs": [{"id": "vpc-sample", "name": "production", "cidr": "10.0.0.0/16", "default": False, "internet": True,
        "subnets": [sub("pub-a", "public-a", "10.0.1.0/24", "eu-west-1a", True, [web1]), sub("pub-b", "public-b", "10.0.2.0/24", "eu-west-1b", True, [web2]),
                    sub("priv-a", "private-a", "10.0.11.0/24", "eu-west-1a", False, [api1, db]), sub("priv-b", "private-b", "10.0.12.0/24", "eu-west-1b", False, [api2])]}],
        "sgs": {"sg-web": {"id": "sg-web", "name": "web", "vpc": "vpc-sample", "rules": [{"ports": "80, 443", "from": ["0.0.0.0/0"]}]},
                "sg-api": {"id": "sg-api", "name": "api", "vpc": "vpc-sample", "rules": [{"ports": "8080", "from": ["sg-web"]}]},
                "sg-db": {"id": "sg-db", "name": "db", "vpc": "vpc-sample", "rules": [{"ports": "5432", "from": ["sg-api"]}]}},
        "edges": [{"from": "internet", "to": web1["id"], "ports": "80, 443"}, {"from": "internet", "to": web2["id"], "ports": "80, 443"},
                  {"from": web1["id"], "to": api1["id"], "ports": "8080"}, {"from": web2["id"], "to": api2["id"], "ports": "8080"},
                  {"from": api1["id"], "to": db["id"], "ports": "5432"}, {"from": api2["id"], "to": db["id"], "ports": "5432"}],
        "lbs": [{"name": "web-alb", "type": "application", "scheme": "internet-facing", "vpc": "vpc-sample", "dns": "", "state": "active"}],
        "counts": {"instances": 5, "running": 4}, "time": time.strftime("%H:%M:%S")}


# ---------- plugin entry ----------
def handle(action, payload, ctx):
    setup = _load_setup(ctx)
    if action == "setup":
        return {"connected": bool(setup), "mode": (setup or {}).get("mode"), "profile": (setup or {}).get("profile"),
                "role_arn": (setup or {}).get("role_arn", ""), "region": (setup or {}).get("region", ""),
                "allow_actions": bool((setup or {}).get("allow_actions")),
                "profiles": aws_profiles(), "regions": REGIONS,
                "key_hint": ((setup or {}).get("key_id", "")[:4] + "…" + (setup or {}).get("key_id", "")[-4:]) if (setup or {}).get("key_id") else ""}
    if action == "connect":
        new = {"role_arn": str(payload.get("role_arn", "")).strip(), "region": str(payload.get("region", "")).strip() or "us-east-1",
               "allow_actions": bool(payload.get("allow_actions"))}
        if payload.get("mode") == "profile":
            new.update(mode="profile", profile=str(payload.get("profile", "default")))
        elif payload.get("key_file"):
            kid, secret = parse_key_file(str(payload["key_file"]))
            new.update(mode="keys", key_id=kid, secret=secret)
        elif setup and setup.get("mode") == "keys":  # keep the imported key, change role/region
            new.update(mode="keys", key_id=setup["key_id"], secret=setup["secret"])
        else:
            raise ValueError("choose an access key file or an AWS profile")
        if new["region"] not in REGIONS:
            raise ValueError("unknown region")
        who = _call(_creds(new), "sts", "us-east-1", {"Action": "GetCallerIdentity", "Version": "2011-06-15"}, host="sts.amazonaws.com")
        _save_setup(ctx, new)
        _cache["key"] = None
        return {"ok": True, "arn": _text(_find(who, "GetCallerIdentityResult"), "Arn")}
    if action == "disconnect":
        try:
            os.remove(_cred_path(ctx))
        except OSError:
            pass
        _cache["key"] = None
        return {"ok": True}
    if action == "instance":
        if not setup:
            raise LookupError("not connected")
        if not setup.get("allow_actions"):
            raise PermissionError("Read-only mode. Turn on \"Allow actions\" under Account… to change instances.")
        iid, op = str(payload.get("id", "")), str(payload.get("op", ""))
        api = {"start": "StartInstances", "stop": "StopInstances", "reboot": "RebootInstances", "terminate": "TerminateInstances"}.get(op)
        if not api or not iid.startswith("i-"):
            raise ValueError("unknown instance action")
        if op == "terminate" and payload.get("confirm") != iid:
            raise PermissionError("terminating needs confirmation")
        region = _region(payload, setup)
        _call(_creds(setup), "ec2", region, {"Action": api, "Version": "2016-11-15", "InstanceId.1": iid})
        _cache["key"] = None
        return {"ok": True}
    if action == "sample":
        return sample()
    if action == "diagram":
        if not setup:
            raise LookupError("not connected")
        region = _region(payload, setup)
        key = (json.dumps(setup, sort_keys=True), region)
        if not payload.get("refresh") and _cache["key"] == key and time.time() - _cache["t"] < 30:
            return _cache["data"]
        data = snapshot(setup, region)
        _cache.update(key=key, t=time.time(), data=data)
        return data
    raise ValueError("unknown action")
