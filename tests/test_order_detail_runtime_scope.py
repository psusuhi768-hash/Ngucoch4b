"""Targeted JS runtime test: execute both inline scripts in their original scope/order.

A stub DOM avoids needing Chromium for this specific lexical-scope regression.
This is NOT Browser E2E or a substitute for live API/UAT.
"""
import re
import shutil
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_order_detail_can_call_self_approval_helper_across_actual_script_scopes(tmp_path):
    node = shutil.which("node")
    assert node, "Node.js is required for the inline-script runtime check"
    html = (ROOT / "frontend" / "index.html").read_text(encoding="utf-8")
    scripts = [s for s in re.findall(r"<script\b[^>]*>(.*?)</script>", html, re.I | re.S) if s.strip()]
    assert len(scripts) == 2
    # Skip only the initial DOM render; call the real renderDetail explicitly below.
    main, replaced = re.subn(r"// Initial Render\s*renderApp\(\);", "// Initial dashboard render skipped by targeted test", scripts[0])
    assert replaced == 1
    main_path, bridge_path = tmp_path / "main.js", tmp_path / "bridge.js"
    main_path.write_text(main, encoding="utf-8")
    bridge_path.write_text(scripts[1], encoding="utf-8")
    runtime = r"""
const vm = require("vm"), fs = require("fs"), assert = require("assert");
const stub = {
  addEventListener(){},
  classList:{add(){},remove(){},contains(){return false}},
  querySelectorAll(){return []}
};
const ctx = vm.createContext({
  console,
  window:{addEventListener(){},parent:{postMessage(){}}},
  document:{getElementById(){return stub},addEventListener(){},querySelectorAll(){return []}},
  setTimeout(){}, clearTimeout(){}, lucide:{createIcons(){}}
});
vm.runInContext(fs.readFileSync(process.argv[1],"utf8"),ctx);
vm.runInContext(fs.readFileSync(process.argv[2],"utf8"),ctx);
// Execute the genuine render function, not a detached helper.
const rendered = vm.runInContext(
  "state.selectedOrderId = getMerchant().orders[0].orderId; renderDetail()",ctx);
assert.equal(typeof rendered,"string");
assert(rendered.includes("Cross-Source Evidence"));
assert.equal(vm.runInContext("typeof isSelfApprovalBlocked",ctx),"function");
assert.equal(vm.runInContext(
  "isSelfApprovalBlocked({backendStatus:'PENDING_L2',approver1Id:'USR-005'},'USR-005')",ctx),true);
assert.equal(vm.runInContext(
  "isSelfApprovalBlocked({backendStatus:'PENDING_L2',approver1Id:'USR-005'},'USR-006')",ctx),false);
console.log("Order Detail runtime scope PASS");
"""
    result = subprocess.run([node, "-e", runtime, str(main_path), str(bridge_path)], capture_output=True, text=True)
    assert result.returncode == 0, result.stderr
    assert "Order Detail runtime scope PASS" in result.stdout
