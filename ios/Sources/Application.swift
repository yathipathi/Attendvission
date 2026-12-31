import UIKit
import WebKit
import CoreBluetooth
import CryptoKit
import Security

@main
class Application: UIResponder, UIApplicationDelegate {
    var window: UIWindow?
    func application(_ application: UIApplication, didFinishLaunchingWithOptions options: [UIApplication.LaunchOptionsKey: Any]?) -> Bool {
        let w = UIWindow(frame: UIScreen.main.bounds)
        w.rootViewController = Classroom()
        window = w
        w.makeKeyAndVisible()
        return true
    }
    var classroom: Classroom? { window?.rootViewController as? Classroom }
    func applicationDidEnterBackground(_ application: UIApplication) { classroom?.pause() }
    func applicationDidBecomeActive(_ application: UIApplication) { classroom?.resume() }
}

final class Classroom: UIViewController, WKUIDelegate, WKNavigationDelegate, CBCentralManagerDelegate, CBPeripheralManagerDelegate {
    let site = URL(string: "https://attendvission.onrender.com")!
    var web: WKWebView!
    var scanner: CBCentralManager?
    var sender: CBPeripheralManager?
    var mode = ""
    var expiry: Timer?
    var sample: (id: String, db: Int, time: TimeInterval)?
    var paused = false
    let bridge = """
    if (location.origin === "https://attendvission.onrender.com") {
      const call = window.prompt.bind(window);
      window.Nearby = Object.freeze({
        radio: value => {call("av.radio",value)},
        stop: () => {call("av.stop","")},
        evidence: code => call("av.sign",code) || ""
      });
    }
    """
    override func viewDidLoad() {
        super.viewDidLoad()
        let config = WKWebViewConfiguration()
        config.allowsInlineMediaPlayback = true
        config.mediaTypesRequiringUserActionForPlayback = []
        config.userContentController.addUserScript(WKUserScript(source: bridge, injectionTime: .atDocumentStart, forMainFrameOnly: true))
        web = WKWebView(frame: .zero, configuration: config)
        web.uiDelegate = self
        web.navigationDelegate = self
        view.backgroundColor = .systemBackground
        view.addSubview(web)
        web.translatesAutoresizingMaskIntoConstraints = false
        let g = view.safeAreaLayoutGuide
        NSLayoutConstraint.activate([web.topAnchor.constraint(equalTo:g.topAnchor), web.bottomAnchor.constraint(equalTo:g.bottomAnchor), web.leadingAnchor.constraint(equalTo:g.leadingAnchor), web.trailingAnchor.constraint(equalTo:g.trailingAnchor)])
        web.load(URLRequest(url: site))
    }
    func trusted(_ url: URL?) -> Bool {
        url?.scheme == "https" && url?.host == site.host && (url?.port ?? 443) == 443
    }
    func webView(_ webView: WKWebView, decidePolicyFor action: WKNavigationAction, decisionHandler: @escaping (WKNavigationActionPolicy) -> Void) {
        decisionHandler(trusted(action.request.url) ? .allow : .cancel)
    }
    func webView(_ webView: WKWebView, didStartProvisionalNavigation navigation: WKNavigation!) { stop() }
    func webViewWebContentProcessDidTerminate(_ webView: WKWebView) { stop(); webView.reload() }
    func webView(_ webView: WKWebView, didFailProvisionalNavigation navigation: WKNavigation!, withError error: Error) {
        guard (error as NSError).code != NSURLErrorCancelled else { return }
        let alert = UIAlertController(title:"Cannot load AttendVision",message:error.localizedDescription,preferredStyle:.alert)
        alert.addAction(UIAlertAction(title:"Retry",style:.default) { [weak self] _ in
            guard let self = self else { return }
            self.web.load(URLRequest(url:self.site))
        })
        present(alert,animated:true)
    }
    // Android's Nearby.evidence returns synchronously. Only the trusted top frame may call it.
    func webView(_ webView: WKWebView, runJavaScriptTextInputPanelWithPrompt prompt: String, defaultText: String?, initiatedByFrame frame: WKFrameInfo, completionHandler: @escaping (String?) -> Void) {
        let origin = frame.securityOrigin
        guard frame.isMainFrame, trusted(webView.url), origin.host == site.host, origin.protocol == "https", [0,443].contains(origin.port), !paused else { completionHandler(nil); return }
        let value = defaultText ?? ""
        switch prompt {
        case "av.stop": stop()
        case "av.radio": start(value)
        case "av.sign": completionHandler(evidence(value)); return
        default:
            let alert = UIAlertController(title:prompt,message:nil,preferredStyle:.alert)
            alert.addTextField { $0.text = defaultText }
            alert.addAction(UIAlertAction(title:"Cancel",style:.cancel) { _ in completionHandler(nil) })
            alert.addAction(UIAlertAction(title:"OK",style:.default) { [weak alert] _ in completionHandler(alert?.textFields?.first?.text) })
            present(alert,animated:true)
            return
        }
        completionHandler("")
    }
    func webView(_ webView: WKWebView, runJavaScriptConfirmPanelWithMessage message: String, initiatedByFrame frame: WKFrameInfo, completionHandler: @escaping (Bool) -> Void) {
        guard frame.isMainFrame, trusted(webView.url) else { completionHandler(false); return }
        let alert = UIAlertController(title:"AttendVision",message:message,preferredStyle:.alert)
        alert.addAction(UIAlertAction(title:"Cancel",style:.cancel) { _ in completionHandler(false) })
        alert.addAction(UIAlertAction(title:"OK",style:.default) { _ in completionHandler(true) })
        present(alert,animated:true)
    }
    func emit(_ value:String) {
        guard !paused, trusted(web.url) else { return }
        web.callAsyncJavaScript("window.bleEvent?.(value)",arguments:["value":value],in:nil,in:.page,completionHandler:nil)
    }
    func stop() {
        expiry?.invalidate()
        if scanner?.isScanning == true { scanner?.stopScan() }
        if sender?.state == .poweredOn { sender?.stopAdvertising() }
        sample = nil
        mode = ""
        UIApplication.shared.isIdleTimerDisabled = false
    }
    func pause() { paused = true; stop() }
    func resume() { if paused { paused = false; emit("Resume Bluetooth") } }
    func valid(_ value:String) -> Bool {
        value.count == 32 && value.range(of:"^a77e11ce[0-9a-f]{24}$",options:.regularExpression) != nil
    }
    func start(_ value:String) {
        stop()
        guard value == "listen" || valid(value) else { return }
        mode = value
        UIApplication.shared.isIdleTimerDisabled = true
        if value == "listen" {
            if let scanner = scanner { centralManagerDidUpdateState(scanner) }
            else { scanner = CBCentralManager(delegate:self,queue:nil) }
        } else {
            expiry = Timer.scheduledTimer(withTimeInterval:13,repeats:false) { [weak self] _ in self?.stop() }
            if let sender = sender { peripheralManagerDidUpdateState(sender) }
            else { sender = CBPeripheralManager(delegate:self,queue:nil) }
        }
    }
    func centralManagerDidUpdateState(_ central:CBCentralManager) {
        guard mode == "listen" else { return }
        sample = nil
        guard central.state == .poweredOn else { emit("Enable Bluetooth and allow access in Settings."); return }
        central.scanForPeripherals(withServices:nil,options:[CBCentralManagerScanOptionAllowDuplicatesKey:true])
    }
    func centralManager(_ central:CBCentralManager, didDiscover peripheral:CBPeripheral, advertisementData:[String:Any], rssi RSSI:NSNumber) {
        guard mode == "listen", (-127 ... -1).contains(RSSI.intValue),
              let ids = advertisementData[CBAdvertisementDataServiceUUIDsKey] as? [CBUUID] else { return }
        for uuid in ids {
            let id = uuid.uuidString.lowercased().replacingOccurrences(of:"-",with:"")
            if valid(id) {
                sample = (id,RSSI.intValue,ProcessInfo.processInfo.systemUptime)
                emit("signal")
                return
            }
        }
    }
    func peripheralManagerDidUpdateState(_ peripheral:CBPeripheralManager) {
        guard valid(mode) else { return }
        guard peripheral.state == .poweredOn else { emit("Enable Bluetooth and allow access in Settings."); return }
        let hex = Array(mode)
        let bytes = stride(from:0,to:32,by:2).compactMap { UInt8(String(hex[$0...($0+1)]),radix:16) }
        peripheral.startAdvertising([CBAdvertisementDataServiceUUIDsKey:[CBUUID(data:Data(bytes))]])
    }
    func peripheralManagerDidStartAdvertising(_ peripheral:CBPeripheralManager,error:Error?) {
        if valid(mode) { emit(error == nil ? "Broadcasting" : "Bluetooth broadcast failed. Restart attendance.") }
    }
    func signingKey() throws -> P256.Signing.PrivateKey {
        var query: [String:Any] = [kSecClass as String:kSecClassGenericPassword,kSecAttrService as String:"org.attendvision.near",kSecAttrAccount as String:"attendance",kSecReturnData as String:true]
        var result:CFTypeRef?
        let status = SecItemCopyMatching(query as CFDictionary,&result)
        if let data = result as? Data { return try P256.Signing.PrivateKey(rawRepresentation:data) }
        guard status == errSecItemNotFound else { throw NSError(domain:NSOSStatusErrorDomain,code:Int(status)) }
        let key = P256.Signing.PrivateKey()
        query.removeValue(forKey:kSecReturnData as String)
        query[kSecValueData as String] = key.rawRepresentation
        query[kSecAttrAccessible as String] = kSecAttrAccessibleWhenUnlockedThisDeviceOnly
        let saved = SecItemAdd(query as CFDictionary,nil)
        guard saved == errSecSuccess else { throw NSError(domain:NSOSStatusErrorDomain,code:Int(saved)) }
        return key
    }
    func evidence(_ code:String) -> String? {
        guard UIApplication.shared.applicationState == .active, mode == "listen", let s = sample,
              ProcessInfo.processInfo.systemUptime - s.time <= 3,
              code.utf8.count <= 10, code.utf8.allSatisfy({ (48...57).contains($0) || (65...90).contains($0) }) else { return nil }
        do {
            let key = try signingKey()
            let signature = try key.signature(for:Data("\(s.id):\(s.db):\(code)".utf8))
            let body:[String:Any] = ["beacon":s.id,"rssi":s.db,"code":code,"key":key.publicKey.derRepresentation.base64EncodedString(),"signature":signature.derRepresentation.base64EncodedString()]
            return String(data:try JSONSerialization.data(withJSONObject:body),encoding:.utf8)
        } catch { return nil }
    }
}
