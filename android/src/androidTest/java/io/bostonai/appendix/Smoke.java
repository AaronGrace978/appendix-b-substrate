package io.bostonai.appendix;

import android.app.*;
import android.content.*;
import android.os.*;
import android.view.*;
import android.widget.TextView;
import org.json.JSONObject;

public class Smoke extends Instrumentation {
    private LabActivity screen;
    private TextView find(View v,String start){
        if(v instanceof TextView && ((TextView)v).getText().toString().startsWith(start))return (TextView)v;
        if(v instanceof ViewGroup){
            ViewGroup g=(ViewGroup)v;
            for(int i=0;i<g.getChildCount();i++){
                TextView child=find(g.getChildAt(i),start);
                if(child!=null)return child;
            }
        }
        return null;
    }
    private void waitFor(String start,boolean tap)throws Exception{
        TextView[] found={null};
        for(int i=0;i<150;i++){
            runOnMainSync(()->{
                found[0]=find(screen.getWindow().getDecorView(),start);
                if(tap && found[0]!=null)found[0].performClick();
            });
            if(found[0]!=null)return;
            Thread.sleep(200);
        }
        throw new Exception("Missing: "+start);
    }
    @Override public void onCreate(Bundle args){start();}
    @Override public void onStart(){
        Bundle data=new Bundle();
        try {
            screen=(LabActivity)startActivitySync(new Intent(getTargetContext(),LabActivity.class)
                    .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK));
            waitFor("Try a local check",true);
            waitFor("Check & save",true);
            waitFor("REFUTED",false);
            waitFor("INDEPENDENTLY VERIFIED",false);
            waitFor("Lab",true);
            waitFor("Check range & save",true);
            waitFor("Both engines found failures at 14 of 101 inputs.",false);
            waitFor("Replay",true);
            waitFor("Replay matched",false);
            JSONObject run=new JSONObject(screen.executePython("from fractions import Fraction\nprint(Fraction(6,7)*49)"));
            if(!run.optBoolean("ok")||!"42".equals(run.optString("stdout").trim()))throw new Exception(run.toString());
            JSONObject figure=new JSONObject("{\"kind\":\"graph\",\"summary\":\"2 vertices\","+
                "\"points\":[[160,16,\"A\",\"#62ebd1\"],[160,224,\"B\",\"#62ebd1\"]],\"edges\":[[0,1]]}");
            runOnMainSync(()->{
                android.widget.LinearLayout panel=new android.widget.LinearLayout(screen);
                screen.drawFigure(panel,figure);
                View chart=panel.getChildAt(1);
                chart.layout(0,0,320,240);
                chart.draw(new android.graphics.Canvas(android.graphics.Bitmap.createBitmap(320,240,
                    android.graphics.Bitmap.Config.ARGB_8888)));
                chart.dispatchTouchEvent(MotionEvent.obtain(0,0,MotionEvent.ACTION_UP,160,16,0));
                if(find(panel,"A")==null)throw new AssertionError("Graph inspection failed");
            });
            JSONObject slow=new JSONObject(screen.executePython("print('checkpoint')\nwhile True: pass"));
            if(slow.optBoolean("ok")||!slow.optBoolean("timed_out")||
                !"checkpoint".equals(slow.optString("stdout").trim()))throw new Exception(slow.toString());
            waitFor("Projects",true);
            waitFor("Project library",false);
            data.putString("result","APPENDIX_OK");
            finish(Activity.RESULT_OK,data);
        } catch(Throwable t){
            android.util.Log.e("LabSmoke","Smoke failed",t);
            data.putString("error",t.toString());
            finish(Activity.RESULT_CANCELED,data);
        }
    }
}
