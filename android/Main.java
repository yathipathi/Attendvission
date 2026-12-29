package org.attendvision.near;
import android.app.Activity;
import android.os.*;
import android.webkit.*;
import android.widget.*;
import android.view.*;
import android.net.Uri;
import android.bluetooth.*;
import android.bluetooth.le.*;
import android.security.keystore.*;
import android.util.Base64;
import java.security.*;
import java.security.spec.ECGenParameterSpec;
import java.util.*;
import org.json.JSONObject;

public class Main extends Activity {
 WebView web;
 String origin, alias, lastBeacon="";
 long lastSeen;
 int strength;
 BluetoothLeAdvertiser broadcaster;
 BluetoothLeScanner scanner;
 AdvertiseCallback adv;
 ScanCallback listener;
 boolean foreground;
 static final String PREFIX="a77e11ce";
 protected void onCreate(Bundle b){
  super.onCreate(b);
  LinearLayout col=new LinearLayout(this);
  col.setOrientation(LinearLayout.VERTICAL);col.setPadding(40,100,40,20);
  TextView title=new TextView(this);title.setText("AttendVision");title.setTextSize(26);col.addView(title);
  TextView help=new TextView(this);help.setText("Enter the trusted HTTPS address provided by your college. Keep the app open during check-in.");col.addView(help);
  EditText input=new EditText(this);input.setSingleLine();input.setHint("https://college.example");input.setText(getPreferences(0).getString("server_v3",""));col.addView(input);
  for(String role:new String[]{"Student check-in","Lecturer dashboard"}){
   Button btn=new Button(this);btn.setText(role);col.addView(btn);
   btn.setOnClickListener(v->{
    try{
     Uri uri=Uri.parse(input.getText().toString().trim());
     if(!"https".equals(uri.getScheme())||uri.getHost()==null||uri.getUserInfo()!=null||!uri.getEncodedAuthority().matches("[A-Za-z0-9.-]+(:[0-9]+)?"))throw new Exception();
     origin="https://"+uri.getEncodedAuthority();
     alias="av-"+origin;
     getPreferences(0).edit().putString("server_v3",origin).apply();
     open(role.startsWith("Student"));
    }catch(Exception ex){input.setError("Use a valid HTTPS server address");}
   });
  }
  ScrollView scroll=new ScrollView(this);scroll.addView(col);setContentView(scroll);
  requestPermissions(new String[]{"android.permission.BLUETOOTH_CONNECT","android.permission.BLUETOOTH_SCAN","android.permission.BLUETOOTH_ADVERTISE","android.permission.CAMERA"},1);
 }
 boolean trusted(String url){return url!=null&&url.startsWith(origin+"/");}
 void open(boolean student){
  web=new WebView(this);
  WebSettings settings=web.getSettings();
  settings.setJavaScriptEnabled(true);settings.setDomStorageEnabled(true);
  settings.setAllowFileAccess(false);settings.setAllowContentAccess(false);
  settings.setMixedContentMode(WebSettings.MIXED_CONTENT_NEVER_ALLOW);
  web.setWebViewClient(new WebViewClient(){
   public boolean shouldOverrideUrlLoading(WebView v,WebResourceRequest req){return !trusted(req.getUrl().toString());}
   public WebResourceResponse shouldInterceptRequest(WebView v,WebResourceRequest req){
    String url=req.getUrl().toString();
    if(trusted(url)||url.startsWith("blob:"+origin+"/"))return null;
    return new WebResourceResponse("text/plain","UTF-8",null);
   }
  });
  web.setWebChromeClient(new WebChromeClient(){
   public void onPermissionRequest(PermissionRequest r){
    if(trusted(r.getOrigin().toString())&&Arrays.asList(r.getResources()).contains(PermissionRequest.RESOURCE_VIDEO_CAPTURE))
     r.grant(new String[]{PermissionRequest.RESOURCE_VIDEO_CAPTURE});
    else r.deny();
   }
  });
  web.addJavascriptInterface(new Bridge(),"Nearby");
  setContentView(web);web.loadUrl(origin+(student?"/#nearby":"/"));
 }
 void emit(String msg){runOnUiThread(()->{if(web!=null&&trusted(web.getUrl()))web.evaluateJavascript("window.bleEvent?.("+JSONObject.quote(msg)+")",null);});}
 BluetoothAdapter adapter(){
  BluetoothAdapter a=getSystemService(BluetoothManager.class).getAdapter();
  if(a==null||!a.isEnabled())throw new IllegalStateException();
  return a;
 }
 void clear(){
  try{if(adv!=null)broadcaster.stopAdvertising(adv);}catch(Exception ignored){}
  try{if(listener!=null)scanner.stopScan(listener);}catch(Exception ignored){}
  adv=null;listener=null;lastBeacon="";
  getWindow().clearFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
 }
 void start(String value){
  clear();if(!foreground)return;
  getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
  try{
   if(value.equals("listen")){
    scanner=adapter().getBluetoothLeScanner();
    listener=new ScanCallback(){
     public void onScanFailed(int code){emit("Scan failed. Check Bluetooth permissions.");}
     public void onScanResult(int type,ScanResult r){
      if(listener!=this||r.getScanRecord()==null||r.getScanRecord().getServiceUuids()==null)return;
      for(ParcelUuid u:r.getScanRecord().getServiceUuids()){
       String id=u.toString().replace("-","");
       if(id.startsWith(PREFIX)){
        strength=r.getRssi();lastSeen=SystemClock.elapsedRealtime();lastBeacon=id;
        emit("signal");return;
       }
      }
     }
    };
    scanner.startScan(null,new ScanSettings.Builder().setScanMode(ScanSettings.SCAN_MODE_LOW_LATENCY).build(),listener);
   }else{
    if(!value.matches("a77e11ce[0-9a-f]{24}"))throw new IllegalArgumentException();
    broadcaster=adapter().getBluetoothLeAdvertiser();
    ParcelUuid id=new ParcelUuid(new UUID(Long.parseUnsignedLong(value.substring(0,16),16),Long.parseUnsignedLong(value.substring(16),16)));
    adv=new AdvertiseCallback(){
      public void onStartFailure(int code){emit("Broadcast failed. Check BLE advertising support.");}
      public void onStartSuccess(AdvertiseSettings s){emit("Broadcasting");}
    };
    broadcaster.startAdvertising(new AdvertiseSettings.Builder().setConnectable(false).setTimeout(13000).setAdvertiseMode(AdvertiseSettings.ADVERTISE_MODE_LOW_LATENCY).build(),new AdvertiseData.Builder().addServiceUuid(id).build(),adv);
   }
  }catch(Exception e){clear();emit("Bluetooth unavailable. Enable Bluetooth and Nearby Devices permission.");}
 }
 public class Bridge{
  @JavascriptInterface public void radio(String value){runOnUiThread(()->start(value));}
  @JavascriptInterface public void stop(){runOnUiThread(()->clear());}
  @JavascriptInterface public String evidence(String code){
   String b=lastBeacon;int db=strength;
   if(!foreground||b.isEmpty()||SystemClock.elapsedRealtime()-lastSeen>3000||!code.matches("[A-Z0-9]{0,10}"))return "";
   try{
    KeyStore ks=KeyStore.getInstance("AndroidKeyStore");ks.load(null);
    if(!ks.containsAlias(alias)){
     KeyPairGenerator gen=KeyPairGenerator.getInstance("EC","AndroidKeyStore");
     gen.initialize(new KeyGenParameterSpec.Builder(alias,KeyProperties.PURPOSE_SIGN).setAlgorithmParameterSpec(new ECGenParameterSpec("secp256r1")).setDigests(KeyProperties.DIGEST_SHA256).build());gen.generateKeyPair();
    }
    Signature s=Signature.getInstance("SHA256withECDSA");
    s.initSign((PrivateKey)ks.getKey(alias,null));s.update((b+":"+db+":"+code).getBytes("UTF-8"));
    return new JSONObject().put("beacon",b).put("code",code).put("rssi",db).put("key",Base64.encodeToString(ks.getCertificate(alias).getPublicKey().getEncoded(),2)).put("signature",Base64.encodeToString(s.sign(),2)).toString();
   }catch(Exception e){return "";}
  }
 }
 protected void onResume(){super.onResume();foreground=true;if(web!=null)emit("Resume Bluetooth");}
 protected void onPause(){foreground=false;clear();super.onPause();}
 protected void onDestroy(){clear();if(web!=null)web.destroy();super.onDestroy();}
}
