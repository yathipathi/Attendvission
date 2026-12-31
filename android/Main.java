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
  origin="https://attendvission.onrender.com";
  alias="av-"+origin;
  home();
  if(!getPreferences(0).getBoolean("permissions42",false)){
   getPreferences(0).edit().putBoolean("permissions42",true).apply();
   askPermissions(true);
  }
 }
 static final int SETUP=103, RADIO_PERMISSION=104, ENABLE_BT=105;
 static final String[] NEARBY={android.Manifest.permission.BLUETOOTH_CONNECT,
    android.Manifest.permission.BLUETOOTH_SCAN,android.Manifest.permission.BLUETOOTH_ADVERTISE};
 String pendingRadio;
 boolean waiting, declined, fromSettings;
 TextView permissions;
 boolean nearbyAllowed(){
  for(String name:NEARBY)if(checkSelfPermission(name)!=android.content.pm.PackageManager.PERMISSION_GRANTED)return false;
  return true;
 }
 void showStatus(){
  if(permissions!=null)permissions.setText("Camera: "+(cameraAllowed()?"allowed":"off")+
      "   ·   Nearby devices: "+(nearbyAllowed()?"allowed":"off"));
 }
 void askPermissions(boolean all){
  ArrayList<String> missing=new ArrayList<>();
  if(all&&!cameraAllowed())missing.add(android.Manifest.permission.CAMERA);
  for(String name:NEARBY)if(checkSelfPermission(name)!=android.content.pm.PackageManager.PERMISSION_GRANTED)missing.add(name);
  if(!missing.isEmpty()){
   waiting=true;
   requestPermissions(missing.toArray(new String[0]),all?SETUP:RADIO_PERMISSION);
  }else showStatus();
 }
 void settings(String why){
  if(isFinishing()||isDestroyed())return;
  new android.app.AlertDialog.Builder(this).setTitle("Allow access")
   .setMessage(why+" Open Permissions in Android app settings to allow access.")
   .setNegativeButton("Not now",null)
   .setPositiveButton("Open settings",(d,i)->{
    fromSettings=true;
    startActivity(new android.content.Intent(android.provider.Settings.ACTION_APPLICATION_DETAILS_SETTINGS,
        Uri.parse("package:"+getPackageName())));
   }).show();
 }
 void resumeRadio(){
  if(!foreground||waiting||pendingRadio==null||web==null)return;
  String value=pendingRadio;
  pendingRadio=null;
  start(value);
 }
 void deniedRadio(String message){
  declined=true;waiting=false;pendingRadio=null;
  emit(message);
 }
 GeolocationPermissions.Callback geoCallback;
 String geoOrigin;
 void finishGeo(boolean allowed){
  if(geoCallback!=null)geoCallback.invoke(geoOrigin,allowed && web!=null && trusted(web.getUrl()),false);
  geoCallback=null;
 }
 PermissionRequest pendingCamera;
 static final int CAMERA_REQUEST=102;
 void cancelPermission(){
  if(pendingCamera!=null){
   PermissionRequest old=pendingCamera;
   pendingCamera=null;
   old.deny();
  }
 }
 public void onRequestPermissionsResult(int request,String[] names,int[] grants){
  super.onRequestPermissionsResult(request,names,grants);
  if(request==118){finishGeo(checkSelfPermission(android.Manifest.permission.ACCESS_COARSE_LOCATION)==0);return;}
  showStatus();
  if(request==SETUP||request==RADIO_PERMISSION){
   waiting=false;
   if(request==SETUP){
    if(!cameraAllowed()||!nearbyAllowed())settings("Camera is used for face scans. Nearby devices is used for Bluetooth attendance.");
   }else if(!nearbyAllowed()){
    deniedRadio("Nearby devices permission is off. Allow it, then try again.");
    settings("Bluetooth attendance needs Nearby devices.");
   }else resumeRadio();
   return;
  }
  if(request!=CAMERA_REQUEST||pendingCamera==null)return;
  PermissionRequest r=pendingCamera;
  pendingCamera=null;
  if(web!=null&&trusted(web.getUrl())&&cameraAllowed()){
   r.grant(new String[]{PermissionRequest.RESOURCE_VIDEO_CAPTURE});
  }else{
   r.deny();
   settings("Allow Camera to scan faces, then retry.");
  }
 }
 boolean cameraAllowed(){
  return checkSelfPermission(android.Manifest.permission.CAMERA)==android.content.pm.PackageManager.PERMISSION_GRANTED;
 }
 ValueCallback<Uri[]> picker;
 int dp(int n){return Math.round(n*getResources().getDisplayMetrics().density);}
 TextView label(LinearLayout box,String text,int size){
  TextView t=new TextView(this);t.setText(text);t.setTextSize(size);
  t.setTextColor(0xff13343c);t.setPadding(0,dp(8),0,dp(12));box.addView(t);return t;
 }
 void button(LinearLayout box,String text,View.OnClickListener action){
  Button b=new Button(this);b.setText(text);b.setAllCaps(false);b.setTextColor(0xffffffff);
  b.setBackgroundTintList(android.content.res.ColorStateList.valueOf(0xff10695e));
  b.setOnClickListener(action);box.addView(b,-1,dp(60));
 }
 void home(){
  declined=false;pendingRadio=null;
  cancelPermission();
  if(web!=null){clear();web.destroy();web=null;}
  ScrollView page=new ScrollView(this);page.setBackgroundColor(0xfff3f8f7);
  LinearLayout box=new LinearLayout(this);box.setOrientation(LinearLayout.VERTICAL);
  box.setPadding(dp(24),dp(60),dp(24),dp(56));page.addView(box);
  ImageView logo=new ImageView(this);logo.setImageDrawable(getApplicationInfo().loadIcon(getPackageManager()));
  box.addView(logo,dp(68),dp(68));
  label(box,"AttendVision",32).setTypeface(null,1);
  label(box,"Choose how to continue",17);
  button(box,"Student check-in",v->open("/#nearby"));
  button(box,"Lecturer and admin sign-in",v->open("/"));
  label(box,"",10);
  label(box,"Attendance, registration or face verification",18).setTypeface(null,1);
  EditText link=new EditText(this);link.setHint("Paste your private link");link.setSingleLine();
  link.setSaveEnabled(false);link.setInputType(0x81);box.addView(link);
  button(box,"Open private link",v->{
   String url=link.getText().toString().trim();
   if(!trusted(url)||!url.substring(origin.length()).matches("/#(attend|verify|join)=[A-Za-z0-9_-]{43}")){
    link.setError("Use a complete AttendVision attendance, registration or verification link.");return;
   }
   open(url.substring(origin.length()));
  });
  label(box,"Internet required. Keep the app open for Bluetooth check-in.",14);
  permissions=label(box,"",14);
  showStatus();
  button(box,"Check permissions",v->{
   if(cameraAllowed()&&nearbyAllowed())Toast.makeText(this,"All required permissions are allowed.",Toast.LENGTH_SHORT).show();
   else askPermissions(true);
  });
  setContentView(page);
 }
 boolean trusted(String url){return url!=null&&(url.equals(origin)||url.startsWith(origin+"/"));}
 void open(String path){
  web=new WebView(this);
  WebSettings settings=web.getSettings();
  settings.setMediaPlaybackRequiresUserGesture(false);
  settings.setJavaScriptEnabled(true);settings.setDomStorageEnabled(true);
  settings.setAllowFileAccess(false);settings.setAllowContentAccess(false);
  settings.setMixedContentMode(WebSettings.MIXED_CONTENT_NEVER_ALLOW);
  web.setWebViewClient(new WebViewClient(){
   int retries;
   void retry(WebView view){
    if(view!=web)return;
    if(++retries<=4){
     Toast.makeText(Main.this,"Waiting for AttendVision. Retrying in 15 seconds…",Toast.LENGTH_LONG).show();
     view.postDelayed(()->{if(view==web)view.loadUrl(origin+path);},15000);
    }else{
     home();
     Toast.makeText(Main.this,"Server unavailable. Check your connection and try again.",Toast.LENGTH_LONG).show();
    }
   }
   public void onReceivedHttpError(WebView v,WebResourceRequest r,WebResourceResponse response){
    if(r.isForMainFrame()&&response.getStatusCode()>=500)retry(v);
   }
   public void onReceivedError(WebView v,WebResourceRequest r,WebResourceError e){
    if(r.isForMainFrame())retry(v);
   }
   public boolean shouldOverrideUrlLoading(WebView v,WebResourceRequest req){return !trusted(req.getUrl().toString());}
   public WebResourceResponse shouldInterceptRequest(WebView v,WebResourceRequest req){
    String url=req.getUrl().toString();
    if(trusted(url)||url.startsWith("blob:"+origin+"/"))return null;
    return new WebResourceResponse("text/plain","UTF-8",null);
   }
  });
  settings.setGeolocationEnabled(true);
  web.setWebChromeClient(new WebChromeClient(){
   public void onGeolocationPermissionsShowPrompt(String site,GeolocationPermissions.Callback cb){
    if(!trusted(site)||!trusted(web.getUrl())){cb.invoke(site,false,false);return;}
    finishGeo(false);geoOrigin=site;geoCallback=cb;
    if(checkSelfPermission(android.Manifest.permission.ACCESS_COARSE_LOCATION)==0)finishGeo(true);
    else requestPermissions(new String[]{android.Manifest.permission.ACCESS_COARSE_LOCATION,android.Manifest.permission.ACCESS_FINE_LOCATION},118);
   }
   public void onGeolocationPermissionsHidePrompt(){finishGeo(false);}
   public boolean onShowFileChooser(WebView v,ValueCallback<Uri[]> cb,FileChooserParams params){
    if(!trusted(v.getUrl()))return false;
    if(picker!=null)picker.onReceiveValue(null);
    picker=cb;
    android.content.Intent intent=params.createIntent();
    intent.putExtra(android.content.Intent.EXTRA_ALLOW_MULTIPLE,params.getMode()==FileChooserParams.MODE_OPEN_MULTIPLE);
    try{startActivityForResult(intent,101);}catch(Exception e){picker=null;cb.onReceiveValue(null);}
    return true;
   }
   public void onPermissionRequest(PermissionRequest r){
    if(!trusted(r.getOrigin().toString())||!Arrays.asList(r.getResources()).contains(PermissionRequest.RESOURCE_VIDEO_CAPTURE)){
     r.deny();return;
    }
    if(cameraAllowed()){
     r.grant(new String[]{PermissionRequest.RESOURCE_VIDEO_CAPTURE});return;
    }
    if(pendingCamera!=null){r.deny();return;}
    pendingCamera=r;
    requestPermissions(new String[]{android.Manifest.permission.CAMERA},CAMERA_REQUEST);
   }
   public void onPermissionRequestCanceled(PermissionRequest r){
    if(pendingCamera==r)pendingCamera=null;
   }
  });
  web.addJavascriptInterface(new Bridge(),"Nearby");
  setContentView(web);web.loadUrl(origin+path);
 }
 protected void onActivityResult(int req,int result,android.content.Intent data){
  super.onActivityResult(req,result,data);
  if(req==ENABLE_BT){
   waiting=false;
   if(result==RESULT_OK)resumeRadio();
   else deniedRadio("Bluetooth is off. Stop and start again to enable it.");
   return;
  }
  if(req!=101||picker==null)return;
  ArrayList<Uri> files=new ArrayList<>();
  if(result==RESULT_OK&&data!=null){
   android.content.ClipData clip=data.getClipData();
   if(clip!=null){for(int i=0;i<clip.getItemCount();i++)files.add(clip.getItemAt(i).getUri());}
   else files.add(data.getData());
  }
  files.removeIf(uri->uri==null||!"content".equals(uri.getScheme()));
  picker.onReceiveValue(files.isEmpty()?null:files.toArray(new Uri[0]));picker=null;
 }
 public void onBackPressed(){if(web!=null)home();else super.onBackPressed();}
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
  if(web==null||declined||value==null||(!value.equals("listen")&&!value.matches("a77e11ce[0-9a-f]{24}")))return;
  if(waiting||!foreground){pendingRadio=value;return;}
  clear();
  if(!nearbyAllowed()){pendingRadio=value;askPermissions(false);return;}
  BluetoothAdapter device=getSystemService(BluetoothManager.class).getAdapter();
  if(device==null){emit("This device does not support Bluetooth.");return;}
  if(!device.isEnabled()){
   pendingRadio=value;waiting=true;
   try{startActivityForResult(new android.content.Intent(BluetoothAdapter.ACTION_REQUEST_ENABLE),ENABLE_BT);}
   catch(Exception e){deniedRadio("Turn Bluetooth on in Android settings and retry.");}
   return;
  }
  getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
  try{
   if(value.equals("listen")){
    scanner=adapter().getBluetoothLeScanner();
    if(scanner==null){clear();emit("Bluetooth scanner unavailable. Turn Bluetooth off and back on.");return;}
    listener=new ScanCallback(){
     public void onScanFailed(int code){emit("Scan failed. Check Bluetooth permissions.");}
     public void onScanResult(int type,ScanResult r){
      if(listener!=this||r.getScanRecord()==null||r.getScanRecord().getServiceUuids()==null)return;
      for(ParcelUuid u:r.getScanRecord().getServiceUuids()){
       String id=u.toString().replace("-","");
       if(id.startsWith(PREFIX) && r.getRssi() < 0 && r.getRssi() >= -120){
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
    if(broadcaster==null){clear();emit("This phone cannot broadcast Bluetooth LE.");return;}
    ParcelUuid id=new ParcelUuid(new UUID(Long.parseUnsignedLong(value.substring(0,16),16),Long.parseUnsignedLong(value.substring(16),16)));
    adv=new AdvertiseCallback(){
      public void onStartFailure(int code){emit("Broadcast failed. Check BLE advertising support.");}
      public void onStartSuccess(AdvertiseSettings s){emit("Broadcasting");}
    };
    broadcaster.startAdvertising(new AdvertiseSettings.Builder().setConnectable(false).setTxPowerLevel(AdvertiseSettings.ADVERTISE_TX_POWER_HIGH).setTimeout(13000).setAdvertiseMode(AdvertiseSettings.ADVERTISE_MODE_LOW_LATENCY).build(),new AdvertiseData.Builder().addServiceUuid(id).build(),adv);
   }
  }catch(Exception e){clear();emit("Bluetooth unavailable. Enable Bluetooth and Nearby Devices permission.");}
 }
 public class Bridge{
  @JavascriptInterface public void radio(String value){runOnUiThread(()->start(value));}
  @JavascriptInterface public void stop(){runOnUiThread(()->{declined=false;pendingRadio=null;clear();});}
  @JavascriptInterface public String evidence(String code){
   String b=lastBeacon;int db=strength;
   if(!foreground||b.isEmpty()||SystemClock.elapsedRealtime()-lastSeen>3000||!code.matches("[A-Z0-9]{0,10}"))return "";
   return signed(b+":"+db+":"+code,b,db,code);
  }
  @JavascriptInterface public String signHybrid(String message){
   if(!foreground||message==null||!message.matches("[A-Za-z0-9_-]{43}:[A-Z0-9]{10}:[a-f0-9]{64}"))return "";
   return signed(message,null,0,null);
  }
  private synchronized String signed(String message,String b,int db,String code){
   try{
    KeyStore ks=KeyStore.getInstance("AndroidKeyStore");ks.load(null);
    if(!ks.containsAlias(alias)){
     KeyPairGenerator gen=KeyPairGenerator.getInstance("EC","AndroidKeyStore");
     gen.initialize(new KeyGenParameterSpec.Builder(alias,KeyProperties.PURPOSE_SIGN).setAlgorithmParameterSpec(new ECGenParameterSpec("secp256r1")).setDigests(KeyProperties.DIGEST_SHA256).build());gen.generateKeyPair();
    }
    Signature s=Signature.getInstance("SHA256withECDSA");
    s.initSign((PrivateKey)ks.getKey(alias,null));s.update(message.getBytes("UTF-8"));
    return new JSONObject().put("beacon",b).put("code",code).put("rssi",db).put("key",Base64.encodeToString(ks.getCertificate(alias).getPublicKey().getEncoded(),2)).put("signature",Base64.encodeToString(s.sign(),2)).toString();
   }catch(Exception e){return "";}
  }
 }
 protected void onResume(){super.onResume();foreground=true;showStatus();
  if(fromSettings){fromSettings=false;declined=false;}
  if(waiting)return;
  if(pendingRadio!=null)resumeRadio();
  else if(web!=null&&!declined)emit("Resume Bluetooth");}
 protected void onPause(){foreground=false;clear();super.onPause();}
 protected void onDestroy(){cancelPermission();clear();if(web!=null)web.destroy();super.onDestroy();}
}
