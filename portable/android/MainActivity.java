package local.duet.listen;

import android.app.Activity;
import android.content.Intent;
import android.media.AudioDeviceInfo;
import android.media.AudioManager;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.provider.Settings;
import android.view.View;
import android.webkit.*;
import android.widget.FrameLayout;
import android.widget.Toast;

public final class MainActivity extends Activity {
    private WebView web;
    private AudioManager sound;
    private ValueCallback<Uri[]> pending;
    private View fullscreen;
    private WebChromeClient.CustomViewCallback leave;
    private FrameLayout frame;

    public final class Phone {
        @JavascriptInterface public boolean isSamsung(){
            return "samsung".equalsIgnoreCase(Build.MANUFACTURER);
        }
        @JavascriptInterface public String devices(){
            int count=0;
            for(AudioDeviceInfo d:sound.getDevices(AudioManager.GET_DEVICES_OUTPUTS)){
                int kind=d.getType();
                // A2DP, BLE headset, BLE speaker, BLE broadcast.
                if(kind==AudioDeviceInfo.TYPE_BLUETOOTH_A2DP||kind==26||kind==27||kind==30)count++;
            }
            return count>0 ? "Bluetooth media outputs detected: "+count+". Check the active pair in the system output panel." :
                "No Bluetooth media output detected. Connect your headphones in Settings.";
        }
        @JavascriptInterface public void bluetooth(){
            runOnUiThread(()->{
                try{startActivity(new Intent(Settings.ACTION_BLUETOOTH_SETTINGS));}
                catch(Exception e){Toast.makeText(MainActivity.this,"Open Settings and select Bluetooth.",Toast.LENGTH_LONG).show();}
            });
        }
        @JavascriptInterface public void volume(){
            runOnUiThread(()->sound.adjustStreamVolume(AudioManager.STREAM_MUSIC,AudioManager.ADJUST_SAME,AudioManager.FLAG_SHOW_UI));
        }
    }

    @Override public void onCreate(Bundle state){
        super.onCreate(state);
        sound=(AudioManager)getSystemService(AUDIO_SERVICE);
        setVolumeControlStream(AudioManager.STREAM_MUSIC);
        frame=new FrameLayout(this);
        frame.setFitsSystemWindows(true);
        web=new WebView(this);
        frame.addView(web);
        setContentView(frame);
        WebSettings settings=web.getSettings();
        settings.setJavaScriptEnabled(true);
        settings.setAllowFileAccess(false);
        settings.setAllowContentAccess(true);
        settings.setAllowFileAccessFromFileURLs(false);
        settings.setAllowUniversalAccessFromFileURLs(false);
        settings.setBlockNetworkLoads(true);
        web.setWebViewClient(new WebViewClient(){
            public boolean shouldOverrideUrlLoading(WebView w,WebResourceRequest request){return true;}
            @Override public boolean shouldOverrideUrlLoading(WebView w,String url){return true;}
        });
        // Only bundled HTML and the local media chooser are available.
        web.addJavascriptInterface(new Phone(),"DuetAndroid");
        web.setWebChromeClient(new WebChromeClient(){
            @Override public boolean onShowFileChooser(WebView view,ValueCallback<Uri[]> cb,FileChooserParams opts){
                if(pending!=null)pending.onReceiveValue(null);
                pending=cb;
                Intent pick=new Intent(Intent.ACTION_OPEN_DOCUMENT);
                pick.addCategory(Intent.CATEGORY_OPENABLE);
                pick.setType("*/*");
                pick.putExtra(Intent.EXTRA_MIME_TYPES,new String[]{"video/*","audio/*"});
                try{startActivityForResult(pick,20);}
                catch(Exception e){cb.onReceiveValue(null);pending=null;}
                return true;
            }
            @Override public void onShowCustomView(View view,CustomViewCallback cb){
                fullscreen=view;leave=cb;frame.addView(view);web.setVisibility(View.GONE);
            }
            @Override public void onHideCustomView(){exitPlayer();}
        });
        web.loadUrl("file:///android_asset/index.html");
    }
    private void exitPlayer(){
        if(fullscreen!=null){
            frame.removeView(fullscreen);fullscreen=null;
            web.setVisibility(View.VISIBLE);leave.onCustomViewHidden();
        }
    }
    @Override protected void onActivityResult(int request,int result,Intent data){
        super.onActivityResult(request,result,data);
        if(request!=20||pending==null)return;
        Uri uri=(result==RESULT_OK&&data!=null)?data.getData():null;
        String type=uri!=null&&"content".equals(uri.getScheme())?getContentResolver().getType(uri):null;
        boolean ok=type!=null&&(type.startsWith("audio/")||type.startsWith("video/"));
        pending.onReceiveValue(ok?new Uri[]{uri}:null);pending=null;
        if(uri!=null&&!ok)Toast.makeText(this,"Choose an audio or video file.",Toast.LENGTH_SHORT).show();
    }
    @Override public void onBackPressed(){if(fullscreen!=null)exitPlayer();else super.onBackPressed();}
    @Override protected void onResume(){
        super.onResume();
        if(web!=null)web.evaluateJavascript("if(window.guide)guide()",null);
    }
    @Override protected void onDestroy(){
        if(pending!=null)pending.onReceiveValue(null);
        frame.removeAllViews();web.destroy();super.onDestroy();
    }
}
