"""Run a real QEMU board image and validate its explicit completion status."""
import hashlib
import json
import math
from pathlib import Path
import queue
import re
import shutil
import subprocess
import tempfile
import threading
import time

from .build import UEFI_ARCHES, require_tool
from .profiles import PROFILES


def run_qemu(target, output, expected=0, timeout=30, input_after_ready=None):
    if not math.isfinite(timeout) or timeout <= 0:
        raise ValueError("emulator timeout must be finite and positive")
    profile, output = PROFILES[target], Path(output).resolve()
    if "emulator" not in profile:
        raise RuntimeError("This target requires the simavr peripheral test harness")
    build = json.loads((output / "build.json").read_text(encoding="utf-8"))
    if build.get("status") != "pass" or build.get("target") != target:
        raise RuntimeError("A successful build of the selected target is required")
    for artifact in ("image", "elf"):
        path = Path(build[artifact])
        if not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest() != build.get(artifact + "_sha256"):
            raise RuntimeError(f"Built {artifact} digest differs; rebuild before running")
    command = [require_tool(profile["emulator"])]
    command += [argument.format(image=build["image"], elf=build["elf"]) for argument in profile["qemu"]]
    command += ["-display", "none", "-monitor", "none", "-serial", "stdio", "-no-reboot"]
    started = time.monotonic()
    process = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    messages = queue.Queue(maxsize=64)
    stopping = threading.Event()

    def read(stream, label):
        while not stopping.is_set():
            data = (stream.read1(4096) if hasattr(stream, "read1") else stream.read(4096)) or None
            while not stopping.is_set():
                try:
                    messages.put((label, data), timeout=0.1)
                    break
                except queue.Full:
                    continue
            if data is None:
                break

    readers = [threading.Thread(target=read, args=(stream, label), daemon=True)
               for stream, label in ((process.stdout, "stdout"), (process.stderr, "stderr"))]
    for reader in readers:
        reader.start()
    captured = {"stdout": bytearray(), "stderr": bytearray()}
    done, sent, status, reason = set(), False, None, "completion marker missing"
    try:
        while time.monotonic() - started < timeout:
            try:
                label, data = messages.get(timeout=0.1)
            except queue.Empty:
                if process.poll() is not None and len(done) == 2:
                    break
                continue
            if data is None:
                done.add(label)
                continue
            captured[label].extend(data)
            if sum(map(len, captured.values())) > 1024 * 1024:
                reason = "emulator output exceeded limit"
                break
            if input_after_ready is not None and not sent and b"TEZZ_HW_READY\n" in captured["stdout"]:
                process.stdin.write(input_after_ready)
                process.stdin.flush()
                sent = True
            match = re.search(rb"TEZZ_HW_EXIT=(-?[0-9]+)\r?\n", captured["stdout"])
            if match:
                status = int(match.group(1))
                reason = "target returned expected status" if status == expected else "target returned unexpected status"
                break
        else:
            reason = "emulator timed out"
        # PC and virt runtimes may exit through a documented emulator test
        # device. Pi firmware halts; stop only the emulator this function owns.
        if status is not None:
            try:
                process.wait(timeout=0.5)
            except subprocess.TimeoutExpired:
                pass
    finally:
        stopping.set()
        if process.poll() is None:
            process.terminate()
        try:
            process.wait(timeout=3)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait(timeout=3)
        for reader in readers:
            reader.join(timeout=1)
        while not messages.empty():
            label, data = messages.get_nowait()
            if data is not None:
                remaining = max(0, 1024 * 1024 - sum(map(len, captured.values())))
                captured[label].extend(data[:remaining])
        for stream in (process.stdin, process.stdout, process.stderr):
            stream.close()
    passed = status == expected and (input_after_ready is None or sent)
    if target == "pc-x86_64" and status is not None and process.returncode != (33 if status == 0 else 35):
        passed, reason = False, "PC did not exit through its expected test device"
    if target == "riscv64-virt" and status is not None and process.returncode != (0 if status == 0 else 1):
        passed, reason = False, "RISC-V did not exit through its expected test device"
    if target == "raspi3b" and process.returncode not in (0, -15):
        passed, reason = False, "Pi emulator exited with an error"
    result = {"target": target, "status": "pass" if passed else "fail", "reason": reason,
              "command": command, "exit": process.returncode, "firmware_status": status,
              "image_sha256": build["image_sha256"], "elf_sha256": build["elf_sha256"],
              "expected_status": expected, "seconds": round(time.monotonic() - started, 3),
              "input_sent": sent, **{key: data.decode("utf-8", errors="replace") for key, data in captured.items()}}
    (output / "run.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    return result


class QmpDisplay:
    def __init__(self, process, frame, timeout):
        self.process = process
        self.frame = frame
        self.deadline = time.monotonic() + timeout
        self.messages = queue.Queue()
        threading.Thread(target=self._read, daemon=True).start()
        if "QMP" not in self._receive():
            raise RuntimeError("QEMU did not start its machine protocol")
        self.command("qmp_capabilities")

    def _read(self):
        try:
            for line in self.process.stdout:
                self.messages.put(json.loads(line))
        except (ValueError, OSError) as error:
            self.messages.put({"error": str(error)})
        finally:
            self.messages.put(None)

    def _receive(self):
        try:
            message = self.messages.get(timeout=max(0, self.deadline - time.monotonic()))
        except queue.Empty as error:
            raise RuntimeError("QEMU display verification timed out") from error
        if message is None:
            raise RuntimeError("QEMU closed its machine protocol")
        return message

    def command(self, name, **arguments):
        request = {"execute": name, "arguments": arguments}
        self.process.stdin.write(json.dumps(request).encode("ascii") + b"\n")
        self.process.stdin.flush()
        while True:
            reply = self._receive()
            if "error" in reply:
                raise RuntimeError(f"QEMU {name} returned {reply['error']}")
            if "return" in reply:
                return reply["return"]

    def capture(self):
        self.command("screendump", filename=self.frame.as_posix())
        data = self.frame.read_bytes()
        encoding, size, depth, pixels = data.split(b"\n", 3)
        width, height = (int(value) for value in size.split())
        if encoding != b"P6" or depth != b"255" or len(pixels) != width * height * 3:
            raise RuntimeError("Incomplete QEMU RGB frame")
        return width, height, pixels

    def until(self, predicate, label):
        while time.monotonic() < self.deadline:
            frame = self.capture()
            if predicate(frame):
                return frame
            time.sleep(0.06)
        raise RuntimeError(f"QEMU display did not show {label}")

    def key(self, key):
        self.command("send-key", keys=[{"type": "qcode", "data": key}], **{"hold-time": 25})
        time.sleep(0.09)

    def pointer(self, x, y):
        self.command("input-send-event", events=[
            {"type": "rel", "data": {"axis": "x", "value": x}},
            {"type": "rel", "data": {"axis": "y", "value": y}},
        ])

    def click(self):
        for down in (True, False):
            self.command("input-send-event", events=[{"type": "btn", "data": {"button": "left", "down": down}}])
            time.sleep(0.09)


def _frame_region(frame, x, y, width, height):
    stride = frame[0] * 3
    data = frame[2]
    return b"".join(data[row * stride + 3 * x:row * stride + 3 * (x + width)]
                    for row in range(y, y + height))


def _cursor_position(frame):
    width, height, pixels = frame
    marker = b"\xf7\xfb\xff"
    index = pixels.find(marker)
    while index >= 0 and index % 3:
        index = pixels.find(marker, index + 1)
    if index < 0:
        return None
    pixel = index // 3
    return pixel % width - 1, pixel // width - 2


def _verify_uefi_ref(display, output, handoff):
    base = b"\x11\x1b\x26"
    alternate = b"\x17\x2c\x28"
    booted = display.until(lambda frame: frame[2][:3] == base, "the TEZZOS workspace")
    width, height, _ = booted
    left = (width - min(width - 24, 552)) // 2
    top = (height - 184) // 2
    text_area = (left + 18, top + 44, 165, 12)
    ready = display.until(lambda frame: b"\x79\xde\xcc" in _frame_region(frame, *text_area),
                          "the firmware timer update")
    shutil.copyfile(display.frame, output / "boot-ready.ppm")
    field = (left + 19, top + 72, 96, 30)
    display.key("a")
    first = display.until(lambda frame: _frame_region(frame, *field) != _frame_region(ready, *field),
                          "the first editor character")
    display.key("b")
    second = display.until(lambda frame: _frame_region(frame, *field) != _frame_region(first, *field),
                           "the second editor character")
    display.key("c")
    display.until(lambda frame: _frame_region(frame, *field) != _frame_region(second, *field),
                  "the third editor character")
    display.key("backspace")
    display.until(lambda frame: _frame_region(frame, *field) == _frame_region(second, *field),
                  "the exact two-character editor contents after Backspace")
    display.key("tab")
    display.key("ret")
    display.until(lambda frame: frame[2][:3] == alternate, "keyboard button activation")
    display.pointer(4, 4)
    center = display.until(lambda frame: _cursor_position(frame) is not None, "the pointer cursor")
    x, y = _cursor_position(center)
    target_x = left + 52
    target_y = top + 146
    for _ in range(26):
        if abs(target_x - x) <= 12 and abs(target_y - y) <= 7:
            break
        dx = max(-18, min(18, (target_x - x) // 3))
        dy = max(-18, min(18, (target_y - y) // 3))
        display.pointer(dx, dy)
        moved = display.until(lambda frame: _cursor_position(frame) not in (None, (x, y)),
                              "cursor movement")
        x, y = _cursor_position(moved)
    if abs(target_x - x) > 12 or abs(target_y - y) > 7:
        raise RuntimeError("The firmware pointer did not reach the display test button")
    display.click()
    display.until(lambda frame: frame[2][:3] == base, "pointer button activation")
    shutil.copyfile(display.frame, output / "boot-pointer.ppm")
    display.key("esc")
    if handoff:
        display.until(lambda frame: frame[2][:3] == b"\x0e\x22\x34", "successful hardware desktop stop")
    else:
        display.until(lambda frame: frame[2][:3] != base, "return to firmware")
    return {"width": width, "height": height, "checks": [
        "scanout", "timer", "text", "backspace", "tab and enter", "pointer and click", "exit"
    ]}


def verify_uefi_gui(arch, output, firmware, variables, timeout=75):
    if not math.isfinite(timeout) or timeout <= 0:
        raise ValueError("emulator timeout must be finite and positive")
    output, firmware, variables = (Path(path).resolve() for path in (output, firmware, variables))
    (output / "uefi-run.json").unlink(missing_ok=True)
    image = output / "EFI" / "BOOT" / UEFI_ARCHES[arch][2]
    report = json.loads((output / f"uefi-{arch}-build.json").read_text(encoding="utf-8"))
    digest = hashlib.sha256(image.read_bytes()).hexdigest()
    if (report.get("status") != "pass" or report.get("target") != "uefi-" + arch
            or not isinstance(report.get("handoff"), bool) or digest != report.get("image_sha256")):
        raise RuntimeError("Build the matching default TEZZOS reference program before verification")
    arm = arch == "arm64"
    handoff = report["handoff"]
    emulator = require_tool("qemu-system-aarch64" if arm else "qemu-system-x86_64")
    devices = ["-machine", "virt", "-cpu", "cortex-a57"] if arm else ["-machine", "q35"]
    if handoff and arm:
        devices += ["-device", "ramfb", "-global", "virtio-mmio.force-legacy=false",
                    "-device", "virtio-keyboard-device", "-device", "virtio-mouse-device"]
    elif not handoff:
        if arm:
            devices += ["-device", "virtio-gpu-pci"]
        else:
            devices[1] += ",i8042=off"
        devices += ["-device", "qemu-xhci", "-device", "usb-kbd", "-device", "usb-mouse"]
    output_log = output / "qemu-uefi.log"
    with tempfile.TemporaryDirectory(prefix=".tezz-qemu-", dir=output) as scratch:
        stage = Path(scratch)
        shutil.copyfile(variables, stage / "vars.fd")
        boot = stage / "disk/EFI/BOOT"
        boot.mkdir(parents=True)
        shutil.copyfile(image, boot / image.name)
        command = [emulator, *devices, "-m", "384", "-nic", "none", "-display", "none", "-monitor", "none",
                   "-qmp", "stdio", "-serial", "file:" + (output / "qemu-serial.log").as_posix(),
                   "-drive", "if=pflash,format=raw,readonly=on,file=" + firmware.as_posix(),
                   "-drive", "if=pflash,format=raw,file=" + (stage / "vars.fd").as_posix(),
                   "-drive", "format=raw,file=fat:rw:" + (stage / "disk").as_posix()]
        with output_log.open("wb") as log:
            process = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=log)
            try:
                display = QmpDisplay(process, stage / "frame.ppm", timeout)
                result = _verify_uefi_ref(display, output, handoff)
            except Exception:
                if (stage / "frame.ppm").is_file():
                    shutil.copyfile(stage / "frame.ppm", output / "boot-last.ppm")
                raise
            finally:
                if process.poll() is None:
                    process.terminate()
                try:
                    process.wait(timeout=4)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait(timeout=4)
                process.stdin.close()
                process.stdout.close()
    result.update(target="uefi-" + arch, status="pass", image_sha256=digest, handoff=handoff,
                  board=devices[1], devices=devices, emulator_version=subprocess.check_output(
                      [emulator, "--version"], text=True, timeout=10).splitlines()[0],
                  firmware_sha256=hashlib.sha256(firmware.read_bytes()).hexdigest(),
                  vars_template_sha256=hashlib.sha256(variables.read_bytes()).hexdigest())
    (output / "uefi-run.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    return result
