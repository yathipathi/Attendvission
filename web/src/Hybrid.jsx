import React, { useEffect, useRef, useState } from "react";
import QRCode from "qrcode";

export function getFix() {
  return new Promise((resolve, reject) => {
    navigator.geolocation.getCurrentPosition(
      ({ coords, timestamp }) =>
        resolve({
          lat: coords.latitude,
          lon: coords.longitude,
          accuracy: coords.accuracy,
          at: timestamp / 1000,
        }),
      reject,
      { enableHighAccuracy: true, timeout: 12000, maximumAge: 0 },
    );
  });
}

export function EnterLink() {
  const [value, set] = useState("");
  const valid =
    value.startsWith(location.origin + "/#attend=") &&
    /^[-_a-zA-Z0-9]{43}$/.test(value.slice(location.origin.length + 9));
  return (
    <details>
      <summary>Use a lecturer’s attendance link</summary>
      <label>
        Paste the link
        <input value={value} onChange={(e) => set(e.target.value.trim())} />
      </label>
      <button disabled={!valid} onClick={() => location.assign(value)}>
        Open check-in
      </button>
    </details>
  );
}

const labels = {
  present: "Present",
  pending: "Needs review",
  outside: "Outside 20 m",
  waiting: "Not checked in",
  rejected: "Rejected",
};
export function LiveRoom({ room, seconds, busy, action }) {
  const [qr, Q] = useState(""),
    [note, N] = useState("");
  const url = room.token ? location.origin + "/#attend=" + room.token : "";
  useEffect(() => {
    let current = true;
    Q("");
    N("");
    if (url)
      QRCode.toDataURL(url, { width: 256, margin: 4 })
        .then((x) => current && Q(x))
        .catch(() => N("Share the link below instead."));
    return () => {
      current = false;
    };
  }, [url]);
  const local =
    /^(localhost|127\.0\.0\.1)$/.test(location.hostname) ||
    location.protocol !== "https:";
  return (
    <section style={{ minWidth: 0 }}>
      <h3>Live attendance · {room.total} students</h3>
      <div className="fields">
        {Object.entries(labels).map(([k, label]) => (
          <div key={k}>
            <strong>{room.counts[k]}</strong> {label}
          </div>
        ))}
      </div>
      {url && seconds > 0 && (
        <>
          {local ? (
            <p>Use the public HTTPS app for a phone link.</p>
          ) : (
            <>
              {qr && (
                <img
                  style={{ width: 256, maxWidth: "100%" }}
                  src={qr}
                  alt="Join this attendance session"
                />
              )}
              <label>
                Temporary classroom link
                <input
                  value={url}
                  readOnly
                  onFocus={(e) => e.target.select()}
                />
              </label>
              <div className="actions">
                <button
                  onClick={async () => {
                    try {
                      await navigator.clipboard.writeText(url);
                      N("Link copied.");
                    } catch {
                      N("Select and copy the link above.");
                    }
                  }}
                >
                  Copy link
                </button>
                {navigator.share && (
                  <button
                    onClick={() => navigator.share({ url }).catch(() => {})}
                  >
                    Share
                  </button>
                )}
              </div>
            </>
          )}
          <p role="status">{note}</p>
          <p>
            Check photo ID and device code in person before approving. Approval
            records attendance and replaces the old phone. Unresolved requests
            stay unverified when the link closes.
          </p>
        </>
      )}
      {[...room.rows]
        .sort(
          (a, b) =>
            Number(b.state === "pending") - Number(a.state === "pending"),
        )
        .map((x) => (
          <div key={x.roll} className="line">
            <strong>
              {x.roll} · {x.name}
            </strong>{" "}
            {labels[x.state]} {x.reason}{" "}
            {x.state === "pending" && url && (
              <>
                <span>Device {x.tag}</span>
                {["approve", "reject"].map((op) => (
                  <button
                    key={op}
                    disabled={busy}
                    onClick={() => {
                      if (confirm(op + " check-in for " + x.roll + "?"))
                        action("review", { action: op, request: x.request });
                    }}
                  >
                    {op === "approve" ? "Approve" : "Reject"}
                  </button>
                ))}
              </>
            )}
          </div>
        ))}
    </section>
  );
}

const b64 = (bytes) => btoa(String.fromCharCode(...new Uint8Array(bytes)));
async function deviceProof(token, code, blob) {
  const digest = await crypto.subtle.digest(
    "SHA-256",
    await blob.arrayBuffer(),
  );
  const message =
    token +
    ":" +
    code +
    ":" +
    Array.from(new Uint8Array(digest), (x) =>
      x.toString(16).padStart(2, "0"),
    ).join("");
  if (window.Nearby?.signHybrid) {
    const result = window.Nearby.signHybrid(message);
    if (!result) throw Error("Unable to sign on this phone. Reopen the app.");
    return JSON.parse(result);
  }
  const db = await new Promise((resolve, reject) => {
    const req = indexedDB.open("av-attendance", 1);
    req.onupgradeneeded = () => req.result.createObjectStore("device");
    req.onsuccess = () => resolve(req.result);
    req.onerror = () => reject(req.error);
  });
  try {
    const pair = await crypto.subtle.generateKey(
      { name: "ECDSA", namedCurve: "P-256" },
      false,
      ["sign", "verify"],
    );
    const stored = await new Promise((resolve, reject) => {
      const tx = db.transaction("device", "readwrite"),
        store = tx.objectStore("device");
      const req = store.get("key");
      req.onsuccess = () => {
        if (!req.result) store.put(pair, "key");
      };
      tx.oncomplete = () => resolve(req.result || pair);
      tx.onabort = () => reject(tx.error);
    });
    return {
      key: b64(await crypto.subtle.exportKey("spki", stored.publicKey)),
      signature: b64(
        await crypto.subtle.sign(
          { name: "ECDSA", hash: "SHA-256" },
          stored.privateKey,
          new TextEncoder().encode(message),
        ),
      ),
    };
  } finally {
    db.close();
  }
}
export function HybridStudent({ api, token }) {
  const [code, C] = useState(""),
    [consent, Y] = useState(false),
    [state, S] = useState("loading"),
    [msg, E] = useState(""),
    [result, R] = useState({}),
    [end, T] = useState(0);
  const video = useRef(),
    stream = useRef(),
    alive = useRef(true);
  function stop() {
    stream.current?.getTracks().forEach((t) => t.stop());
    stream.current = null;
    if (video.current) video.current.srcObject = null;
    window.Nearby?.stop();
  }
  useEffect(() => {
    alive.current = true;
    api("hybrid/status", { token })
      .then((d) => {
        T(Date.now() + d.seconds * 1000);
        S("ready");
      })
      .catch((e) => {
        S("closed");
        E(e.message);
      });
    return () => {
      alive.current = false;
      stop();
    };
  }, []);
  useEffect(() => {
    if (!end || ["present", "rejected", "closed"].includes(state)) return;
    const timeout = setTimeout(
      () => {
        stop();
        S("closed");
        E("Link expired. Ask your lecturer to review the roster.");
      },
      Math.max(0, end - Date.now()),
    );
    return () => clearTimeout(timeout);
  }, [state, end]);
  useEffect(() => {
    if (state !== "pending") return;
    let mounted = true;
    const timer = setInterval(async () => {
      try {
        const d = await api("hybrid/status", {
          token,
          receipt: result.receipt,
        });
        if (mounted) S(d.state);
      } catch (e) {
        if (mounted) {
          E(e.message);
          if (/closed|expired|replaced/i.test(e.message)) S("closed");
        }
      }
    }, 5000);
    return () => {
      mounted = false;
      clearInterval(timer);
    };
  }, [state, result]);
  async function open() {
    E("");
    S("opening");
    try {
      const s = await navigator.mediaDevices.getUserMedia({
        video: { facingMode: "user" },
        audio: false,
      });
      if (!alive.current || Date.now() >= end) {
        s.getTracks().forEach((t) => t.stop());
        return;
      }
      stream.current = s;
      video.current.srcObject = s;
      await video.current.play();
      window.Nearby?.radio("listen");
      S("camera");
    } catch {
      stop();
      S("ready");
      E("Allow camera access, then try again.");
    }
  }
  async function send() {
    S("sending");
    E("Checking location and selfie…");
    try {
      const v = video.current,
        c = document.createElement("canvas");
      if (!v.videoWidth) throw Error("Wait for the camera and retry.");
      const scale = Math.min(1, 960 / Math.max(v.videoWidth, v.videoHeight));
      c.width = v.videoWidth * scale;
      c.height = v.videoHeight * scale;
      c.getContext("2d").drawImage(v, 0, 0, c.width, c.height);
      const file = await new Promise((r) => c.toBlob(r, "image/jpeg", 0.9));
      stream.current?.getTracks().forEach((t) => t.stop());
      const fix = await getFix().catch(() => null);
      const proof = await deviceProof(token, code, file);
      const radio = JSON.parse(window.Nearby?.evidence(code) || "null");
      stop();
      if (Date.now() >= end || !alive.current) return;
      const form = new FormData();
      form.append(
        "data",
        JSON.stringify({ token, code, fix, radio, ...proof }),
      );
      form.append("file", file, "selfie.jpg");
      const response = await api("hybrid/checkin", form);
      R(response);
      S(response.state);
      E("");
    } catch (e) {
      stop();
      S("ready");
      E(e.message || "Check your connection and retry.");
    }
  }
  return (
    <main className="join">
      <section>
        <h1>AttendVision</h1>
        <h2>Classroom check-in</h2>
        {state === "loading" && <p>Checking the link…</p>}
        {state === "outside" && (
          <p>
            Outside the 20 m radius. Move closer to your lecturer and retry.
          </p>
        )}
        {["ready", "outside"].includes(state) && (
          <>
            <label>
              Roll number / College ID
              <input
                value={code}
                maxLength={10}
                onChange={(e) => C(e.target.value.trim().toUpperCase())}
              />
            </label>
            <p>
              Use the same phone and browser each time. A new browser can
              replace your previous device. Your selfie is compared with your
              enrolled face. We check your location once within 20 m of the
              lecturer. GPS coordinates and selfies are not saved in attendance
              records. Uncertain readings may require Bluetooth or in-person
              review.
            </p>
            <label>
              <input
                type="checkbox"
                checked={consent}
                onChange={(e) => Y(e.target.checked)}
              />{" "}
              I agree to the selfie, location and device check. I can ask for
              manual attendance.
            </label>
            <button
              disabled={!consent || !/^[A-Z0-9]{10}$/.test(code)}
              onClick={open}
            >
              Start camera
            </button>
          </>
        )}
        <video
          ref={video}
          hidden={state !== "camera"}
          muted
          playsInline
          style={{ maxWidth: "100%", maxHeight: "50vh" }}
        />
        {state === "camera" && (
          <div className="actions">
            <button onClick={send}>Take selfie and check in</button>
            <button
              onClick={() => {
                stop();
                S("ready");
              }}
            >
              Cancel
            </button>
          </div>
        )}
        {state === "pending" && (
          <p>
            Waiting for lecturer approval. Show your college ID and device code{" "}
            <strong>{result.tag}</strong>.
          </p>
        )}
        {state === "present" && <strong>Present · attendance recorded</strong>}
        {state === "rejected" && (
          <p>Request rejected. Contact your lecturer.</p>
        )}
        <p role="status">{msg}</p>
      </section>
    </main>
  );
}
