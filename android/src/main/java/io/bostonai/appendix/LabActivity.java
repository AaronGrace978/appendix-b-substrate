package io.bostonai.appendix;

import android.app.*;
import android.content.*;
import android.graphics.*;
import android.graphics.drawable.GradientDrawable;
import android.os.*;
import android.text.InputType;
import android.view.*;
import android.widget.*;
import com.chaquo.python.*;
import com.chaquo.python.android.AndroidPlatform;
import java.io.*;
import java.nio.charset.StandardCharsets;
import java.util.concurrent.*;
import java.util.function.Consumer;
import org.json.*;

public class LabActivity extends Activity {
    private static final int INK=0xffe9f0f6, PALE=0xffa5b4c7, MINT=0xff62ebd1, PURPLE=0xffc7b6ff,
            AMBER=0xffffc479, RED=0xffff929a, BASE=0xff090e15, CARD=0xff111b27, EDGE=0xff253446;
    private static final String[] PROVIDERS={"openai","anthropic","openrouter","ollama-cloud"};
    private final ExecutorService queue=Executors.newSingleThreadExecutor();
    private final Handler ui=new Handler(Looper.getMainLooper());
    private SharedPreferences prefs;
    private LinearLayout root, feed, composer, tabs;
    private ScrollView scroll;
    private TextView title, status, send, live, settings, adaptive, code;
    private EditText prompt;
    private volatile boolean cancelled;
    private boolean busy, coding=true, adapt=true, protocol=true;
    private String provider, model, key="", pid="", page="Chat", exportText;
    private JSONObject project;
    private StringBuilder buffer;
    private long lastPaint;

    static JSONObject obj(Object... pairs) {
        JSONObject o=new JSONObject();
        try { for(int i=0;i<pairs.length;i+=2) o.put((String)pairs[i],pairs[i+1]); }
        catch(JSONException e) { throw new IllegalArgumentException(e); }
        return o;
    }
    private int dp(int n){ return Math.round(n*getResources().getDisplayMetrics().density); }
    private void pad(View v,int x,int y){ v.setPadding(dp(x),dp(y),dp(x),dp(y)); }
    private GradientDrawable box(int color,int border,int radius){
        GradientDrawable d=new GradientDrawable(); d.setColor(color); d.setCornerRadius(dp(radius));
        if(border!=0)d.setStroke(dp(1),border); return d;
    }
    private LinearLayout stack(LinearLayout parent,boolean row){
        LinearLayout v=new LinearLayout(this); v.setOrientation(row?LinearLayout.HORIZONTAL:LinearLayout.VERTICAL);
        if(row)v.setGravity(Gravity.CENTER_VERTICAL);
        if(parent!=null)parent.addView(v,new LinearLayout.LayoutParams(-1,-2));
        return v;
    }
    void drawFigure(LinearLayout parent,JSONObject figure){
        JSONArray points=figure.optJSONArray("points"), edges=figure.optJSONArray("edges");
        boolean graph=edges!=null;
        int n=points.length();
        float[] x=new float[n], y=new float[n];
        int[] colors=new int[n];
        for(int i=0;i<n;i++){
            JSONArray p=points.optJSONArray(i);
            x[i]=(float)p.optDouble(0);
            y[i]=(float)p.optDouble(1);
            colors[i]=Color.parseColor(p.optString(3));
        }
        text(parent,figure.optString("summary"),14,MINT,true);
        if(figure.has("facts"))text(parent,figure.optString("facts"),13,PALE,false);
        TextView info=text(parent,graph?"Tap a vertex to inspect its neighbors":"Tap a sample to inspect its value",13,PALE,false);
        View chart=new View(this){
            final Paint pen=new Paint(Paint.ANTI_ALIAS_FLAG);
            int selected=-1;
            float scale(){return Math.min(getWidth()/320f,getHeight()/240f);}
            @Override protected void onDraw(Canvas c){
                float s=scale();
                c.translate(getWidth()/2f,getHeight()/2f);
                c.scale(s,s);
                c.translate(-160,-120);
                pen.setStyle(Paint.Style.FILL);
                pen.setStrokeWidth(1);
                if(graph){
                    for(int i=0;i<edges.length();i++){
                        JSONArray e=edges.optJSONArray(i);
                        int a=e.optInt(0), b=e.optInt(1);
                        pen.setColor(a==selected||b==selected?MINT:0xff64788f);
                        c.drawLine(x[a],y[a],x[b],y[b],pen);
                    }
                }else{
                    pen.setColor(EDGE);
                    for(int j=24;j<=216;j+=96)c.drawLine(16,j,304,j,pen);
                    pen.setColor(MINT);
                    pen.setStrokeWidth(2);
                    for(int i=1;i<n;i++)c.drawLine(x[i-1],y[i-1],x[i],y[i],pen);
                }
                float radius=graph?Math.min(10,280f/n):3;
                pen.setTextAlign(Paint.Align.CENTER);
                pen.setTextSize(9);
                if(graph||n<=48)for(int i=0;i<n;i++){
                    pen.setColor(colors[i]);
                    c.drawCircle(x[i],y[i],radius,pen);
                    if(graph&&radius>=7){
                        pen.setColor(BASE);
                        c.drawText(String.valueOf(i),x[i],y[i]+3,pen);
                    }
                }
                if(selected>=0){
                    pen.setColor(INK);
                    pen.setStyle(Paint.Style.STROKE);
                    c.drawCircle(x[selected],y[selected],radius+3,pen);
                }
            }
            @Override public boolean onTouchEvent(MotionEvent event){
                if(event.getAction()==MotionEvent.ACTION_UP){
                    float px=(event.getX()-getWidth()/2f)/scale()+160;
                    float py=(event.getY()-getHeight()/2f)/scale()+120;
                    double best=Double.MAX_VALUE;
                    for(int i=0;i<n;i++){
                        double d=Math.hypot(px-x[i],graph?py-y[i]:0);
                        if(d<best){best=d;selected=i;}
                    }
                    info.setText(points.optJSONArray(selected).optString(2));
                    invalidate();
                    performClick();
                }
                return true;
            }
        };
        chart.setContentDescription(figure.optString("summary"));
        parent.addView(chart,parent.indexOfChild(info),new LinearLayout.LayoutParams(-1,dp(240)));
    }

    private void flex(View v){ v.setLayoutParams(new LinearLayout.LayoutParams(0,-2,1)); }
    private TextView text(LinearLayout parent,String s,int size,int color,boolean bold){
        TextView v=new TextView(this); v.setText(s); v.setTextSize(size); v.setTextColor(color);
        v.setTypeface(Typeface.create("sans-serif",bold?Typeface.BOLD:Typeface.NORMAL));
        v.setLineSpacing(dp(2),1); pad(v,0,4); parent.addView(v); return v;
    }
    private TextView button(LinearLayout p,String label,int tint,Runnable action){
        TextView v=text(p,label,14,tint,true); pad(v,11,6);
        v.setMinHeight(dp(48)); v.setGravity(Gravity.CENTER); v.setFocusable(true);
        v.setOnClickListener(x -> action.run()); return v;
    }
    private LinearLayout card(){
        LinearLayout c=stack(feed,false); c.setBackground(box(CARD,EDGE,16)); pad(c,16,13);
        ((LinearLayout.LayoutParams)c.getLayoutParams()).bottomMargin=dp(12); return c;
    }
    private EditText field(LinearLayout p,String hint,String value){
        EditText e=new EditText(this); e.setHint(hint); e.setText(value); e.setTextColor(INK);
        e.setTextSize(16); e.setHintTextColor(PALE); e.setBackground(box(BASE,EDGE,12));
        e.setMinHeight(dp(48)); pad(e,12,9); p.addView(e,new LinearLayout.LayoutParams(-1,-2)); return e;
    }
    private void show(String msg){ Toast.makeText(this,msg,Toast.LENGTH_LONG).show(); }
    private void bottom(){ scroll.post(()->scroll.fullScroll(View.FOCUS_DOWN)); }
    private String value(EditText e){ return e.getText().toString().trim(); }

    @Override protected void onCreate(Bundle saved){
        super.onCreate(saved);
        prefs=getSharedPreferences("lab",MODE_PRIVATE);
        provider=prefs.getString("provider","openai"); model=prefs.getString("model","");
        pid=prefs.getString("project",""); coding=prefs.getBoolean("code",true);
        adapt=prefs.getBoolean("adaptive",true); protocol=prefs.getBoolean("protocol",true);
        root=stack(null,false); root.setBackgroundColor(BASE); setContentView(root);
        root.setOnApplyWindowInsetsListener((v,insets)->{
            if(Build.VERSION.SDK_INT>=30){
                Insets i=insets.getInsets(WindowInsets.Type.systemBars()|WindowInsets.Type.ime()|WindowInsets.Type.displayCutout());
                v.setPadding(i.left,i.top,i.right,i.bottom);
            }
            return insets;
        });
        if(Build.VERSION.SDK_INT>=30)getWindow().setDecorFitsSystemWindows(false);
        else root.setFitsSystemWindows(true);
        LinearLayout bar=stack(root,true); pad(bar,14,6);
        ImageView mark=new ImageView(this); mark.setImageResource(R.drawable.icon);
        bar.addView(mark,new LinearLayout.LayoutParams(dp(40),dp(40)));
        title=button(bar,"Appendix B  ▾",INK,this::projects); flex(title); title.setMaxLines(2);
        title.setGravity(Gravity.CENTER_VERTICAL); title.setTextSize(17);
        settings=button(bar,"Model",MINT,this::configure);
        status=text(root,"Opening your local lab…",12,PALE,false); pad(status,18,6); status.setMaxLines(3);
        scroll=new ScrollView(this); scroll.setFillViewport(true);
        root.addView(scroll,new LinearLayout.LayoutParams(-1,0,1));
        feed=stack(null,false); pad(feed,14,10); scroll.addView(feed);
        composer=stack(root,false); pad(composer,14,3);
        prompt=field(composer,"Ask a research question…",prefs.getString("draft",""));
        prompt.setMaxLines(5); prompt.setGravity(Gravity.TOP); prompt.setInputType(InputType.TYPE_CLASS_TEXT|
                InputType.TYPE_TEXT_FLAG_MULTI_LINE|InputType.TYPE_TEXT_FLAG_CAP_SENTENCES);
        LinearLayout controls=stack(composer,true);
        adaptive=button(controls,"",MINT,this::cycle); flex(adaptive);
        code=button(controls,"",MINT,()->{ if(!busy){coding=!coding; toggles();} }); flex(code);
        send=button(controls,"Send  ↑",BASE,()->{
            if(busy){cancelled=true;status.setText("Stopping…");}
            else ask(value(prompt),false);
        });
        send.setBackground(box(MINT,0,14)); toggles();
        tabs=stack(root,true); tabs.setBackgroundColor(CARD); pad(tabs,2,3);
        for(String name:new String[]{"Chat","Evidence","Lab","Projects"})
            flex(button(tabs,name,PALE,()->{ if(!busy) {page=name; draw();} }));
        if(!pid.isEmpty())open(pid); else refresh();
    }
    private void cycle(){
        if(busy)return;
        if(adapt){ adapt=false; protocol=true; }
        else if(protocol)protocol=false;
        else { adapt=true; protocol=true; }
        toggles();
    }
    private void toggles(){
        adaptive.setText(adapt?"Adaptive":protocol?"Protocol":"Standard");
        code.setText(coding?"✓ Python":"Python off"); code.setTextColor(coding?MINT:PALE);
        prefs.edit().putBoolean("code",coding).putBoolean("adaptive",adapt).putBoolean("protocol",protocol).apply();
    }
    @Override protected void onPause(){
        prefs.edit().putString("draft",value(prompt)).apply();
        super.onPause();
    }
    @Override protected void onDestroy(){ cancelled=true; queue.shutdownNow(); super.onDestroy(); }
    public boolean stopped(){return cancelled || isDestroyed();}
    public String executePython(String source) throws InterruptedException {return new OfflineRunner(this).run(source);}
    public void delta(String chunk){
        buffer.append(chunk);
        long now=SystemClock.elapsedRealtime();
        if(now-lastPaint<120)return;
        lastPaint=now;
        String pending=buffer.toString();
        ui.post(()->{ if(live!=null){live.setText(pending); bottom();} });
    }
    public void ran(boolean ok){ui.post(()->status.setText(ok?"Python executed · continuing…":"Python failed · reviewing…"));}

    private void request(JSONObject req,Consumer<Object> done){
        if(busy)return;
        busy=true; cancelled=false; buffer=new StringBuilder();
        boolean chat="chat".equals(req.optString("action"));
        send.setText(chat?"Stop":"…"); send.setEnabled(chat);
        status.setText(chat?"Working · "+model:"Loading…");
        queue.execute(()->{
            try {
                synchronized(Python.class){
                    if(!Python.isStarted())Python.start(new AndroidPlatform(getApplicationContext()));
                }
                String raw=Python.getInstance().getModule("mobile").callAttr("invoke",
                        new File(getFilesDir(),"research").getPath(),req.toString(),this).toString();
                Object value=new JSONObject(raw).get("value");
                ui.post(()->{if(!isDestroyed()){finishRequest();done.accept(value);}});
            } catch(Exception error){
                String message=String.valueOf(error.getMessage());
                ui.post(()->{
                    if(isDestroyed())return;
                    finishRequest();
                    if(chat)open(pid);
                    else if(project==null && !pid.isEmpty()){pid="";refresh();}
                    show(message.substring(0,Math.min(260,message.length())));
                });
            }
        });
    }
    private void finishRequest(){
        live=null; busy=false; prompt.setEnabled(true); send.setEnabled(true);send.setText("Send  ↑");
        status.setText(model.isEmpty()?"Offline checks available · choose a model to chat":provider+"  /  "+model);
    }
    private JSONObject config(){return obj("name",provider,"model",model,"key",key);}
    private void configure(){
        if(busy)return;
        LinearLayout panel=stack(null,false);pad(panel,20,12);
        Spinner list=new Spinner(this);
        list.setAdapter(new ArrayAdapter<>(this,android.R.layout.simple_spinner_dropdown_item,PROVIDERS));
        for(int i=0;i<PROVIDERS.length;i++)if(PROVIDERS[i].equals(provider))list.setSelection(i);
        panel.addView(list);
        EditText name=field(panel,"Model ID",model); name.setSingleLine();
        EditText token=field(panel,"API key · this session only",key);
        token.setInputType(InputType.TYPE_CLASS_TEXT|InputType.TYPE_TEXT_VARIATION_PASSWORD);
        token.setImportantForAutofill(View.IMPORTANT_FOR_AUTOFILL_NO_EXCLUDE_DESCENDANTS);
        list.setOnItemSelectedListener(new AdapterView.OnItemSelectedListener(){
            String previous=provider;
            public void onNothingSelected(AdapterView<?> p){}
            public void onItemSelected(AdapterView<?> p,View v,int i,long id){
                if(!previous.equals(PROVIDERS[i])){token.setText("");name.setText("");previous=PROVIDERS[i];}
            }
        });
        button(panel,"Browse models",MINT,()->request(obj("action","models","provider",
            obj("name",list.getSelectedItem().toString(),"key",value(token),"model","")),r->{
                JSONArray a=(JSONArray)r; String[] options=new String[a.length()];
                for(int i=0;i<a.length();i++)options[i]=a.optString(i);
                new AlertDialog.Builder(this).setItems(options,(d,i)->name.setText(options[i])).show();
            }));
        text(panel,"Your question and project context go to this provider. Usage may incur charges. Local notes and runs persist on this phone.",13,PALE,false);
        new AlertDialog.Builder(this).setTitle("Connect a model").setView(panel)
            .setNegativeButton("Cancel",null).setPositiveButton("Save",(d,i)->{
                provider=list.getSelectedItem().toString(); model=value(name); key=value(token);
                prefs.edit().putString("model",model).putString("provider",provider).apply();
                if(!busy)finishRequest();
            }).show();
    }
    private void ask(String question,boolean resume){
        if(busy||question.isEmpty()||project==null)return;
        if(model.isEmpty()||key.isEmpty()){configure();return;}
        prompt.setEnabled(false);
        page="Chat";draw();
        text(card(),question,16,MINT,true); live=text(card(),"Connecting…",15,INK,false);bottom();
        request(obj("action","chat","project",pid,"provider",config(),"protocol",protocol,"adaptive",adapt,
                "code",coding,"resume",resume,"messages",new JSONArray().put(obj("role","user","content",question))),
                r->{ if(!resume && value(prompt).equals(question))prompt.setText(""); open(pid); });
    }
    private void projects(){ if(!busy){page="Projects"; draw();} }
    private void refresh(){
        request(obj("action","project","op","list"),r->{
            JSONArray a=(JSONArray)r;
            if(a.length()==0)create("Research notebook",false);
            else if(pid.isEmpty())open(a.optJSONObject(0).optString("id"));
            else for(int i=0;i<a.length();i++){
                JSONObject p=a.optJSONObject(i);
                String id=p.optString("id");
                button(feed,(pid.equals(id)?"●  ":"")+p.optString("name"),pid.equals(id)?MINT:INK,()->open(id));
            }
        });
    }
    private void load(Object result){
        project=(JSONObject)result; pid=project.optString("id"); prefs.edit().putString("project",pid).apply();
        title.setText(project.optString("name")+"  ▾");page="Chat";draw();
    }
    private void open(String id){request(obj("action","project","op","open","project",id),this::load);}
    private void create(String name,boolean branch){
        request(obj("action","project","op",branch?"fork":"create","project",pid,"name",name),this::load);
    }
    private void nameProject(boolean branch){
        if(busy)return;
        LinearLayout panel=stack(null,false);pad(panel,18,10);
        EditText e=field(panel,"Investigation name",""); e.setSingleLine();
        new AlertDialog.Builder(this).setTitle(branch?"Branch this project":"New project").setView(panel)
            .setNegativeButton("Cancel",null).setPositiveButton("Create",(d,i)->create(value(e),branch)).show();
    }
    private void export(String type){
        request(obj("action","project","op","export","project",pid,"format",type),r->saveDocument((String)r,"Appendix-B."+type));
    }
    private void saveDocument(String content,String name){
        exportText=content;
        startActivityForResult(new Intent(Intent.ACTION_CREATE_DOCUMENT).addCategory(Intent.CATEGORY_OPENABLE)
            .setType(name.endsWith(".md")?"text/markdown":"application/json")
            .putExtra(Intent.EXTRA_TITLE,name),44);
    }
    @Override protected void onActivityResult(int code,int result,Intent data){
        super.onActivityResult(code,result,data);
        if(code!=44||result!=RESULT_OK||data==null||exportText==null)return;
        try(OutputStream out=getContentResolver().openOutputStream(data.getData())){
            out.write(exportText.getBytes(StandardCharsets.UTF_8)); show("Saved report");
        }catch(Exception e){show("Could not write the report");}
        exportText=null;
    }
    private void draw(){
        feed.removeAllViews(); live=null;
        composer.setVisibility(page.equals("Chat")?View.VISIBLE:View.GONE);
        for(int i=0;i<tabs.getChildCount();i++){
            TextView t=(TextView)tabs.getChildAt(i);
            t.setTextColor(page.contentEquals(t.getText())?MINT:PALE);
        }
        scroll.scrollTo(0,0);
        if(page.equals("Projects")){
            LinearLayout c=card();text(c,"Project library",21,INK,true);
            text(c,"Branch to try another strategy while keeping the original record.",14,PALE,false);
            LinearLayout row=stack(c,true);
            button(row,"＋ New",MINT,()->nameProject(false));button(row,"Branch",PURPLE,()->nameProject(true));
            LinearLayout exports=stack(c,true);
            button(exports,"Save Markdown",MINT,()->export("md"));button(exports,"JSON",MINT,()->export("json"));
            button(c,"Delete project",RED,()->new AlertDialog.Builder(this).setTitle("Delete this local project and all its runs?")
                .setNegativeButton("Cancel",null).setPositiveButton("Delete",(d,i)->
                    request(obj("action","project","op","delete","project",pid),r->{pid="";refresh();})).show());
            refresh();return;
        }
        if(page.equals("Lab")){lab();return;}
        if(project==null)return;
        JSONArray items=project.optJSONArray("items");
        boolean evidence=page.equals("Evidence");
        if(items.length()==0){
            LinearLayout c=card();
            text(c,evidence?"EVIDENCE LEDGER":"APPENDIX B    /    01",12,MINT,true);
            text(c,evidence?"No checks yet":"What are you testing?",23,INK,true);
            text(c,"Use the Lab for an offline check or connect a model to explore a question. Runs and claims stay in this project.",15,PALE,false);
            button(c,"Try a local check  →",MINT,()->{page="Lab";draw();});
            if(!evidence){
                button(c,"Choose a model  →",PURPLE,this::configure);
                LinearLayout starters=card();
                text(starters,"START A QUESTION",12,PURPLE,true);
                starter(starters,"Coin patterns","Does HTH or HTT appear first more often with a fair coin? Verify using exact fractions.");
                starter(starters,"Random walks","Can adding a shortcut to a graph increase a hitting time? Find and check a small example.");
                starter(starters,"Prime runs","Find the first nonnegative n where n² + n + 41 is composite. Check each earlier value.");
            }
        }
        for(int i=0;i<items.length();i++){
            JSONObject item=items.optJSONObject(evidence?items.length()-1-i:i);
            JSONObject r=item.optJSONObject("result");String q=item.optString("question");
            LinearLayout c=card();text(c,q,16,MINT,true).setTextIsSelectable(true);
            text(c,r.optString("model")+"  ·  "+r.optString("strategy","local check").replace('_',' '),12,PALE,false);
            if(!evidence){
                JSONArray segments=r.optJSONArray("segments");
                if(segments==null||segments.length()==0)text(c,r.optString("text"),15,INK,false).setTextIsSelectable(true);
                else for(int j=0;j<segments.length();j++){
                    JSONObject s=segments.optJSONObject(j);
                    if(s.optString("type").equals("run")){
                        boolean ok=s.optBoolean("ok");
                        button(c,s.optBoolean("timed_out")?"! Python timed out  ·  inspect partial output":
                            ok?"✓ Python executed  ·  inspect":"! Python failed  ·  inspect",ok?MINT:RED,
                            ()->inspect(s));
                        JSONArray figures=s.optJSONArray("figures");
                        if(figures!=null)for(int k=0;k<figures.length();k++)drawFigure(c,figures.optJSONObject(k));
                    } else text(c,s.optString("text"),15,s.optString("type").equals("notice")?AMBER:INK,false).setTextIsSelectable(true);
                }
            }
            JSONArray rows=r.optJSONArray("ledger");
            if(rows!=null)for(int j=0;j<rows.length();j++){
                JSONObject row=rows.optJSONObject(j);String state=row.optString("status");
                int tint=state.equals("refuted")?RED:state.equals("independently verified")?MINT:state.equals("executed")?PURPLE:AMBER;
                text(c,state.toUpperCase(java.util.Locale.ROOT)+"  ·  "+row.optString("claim"),13,tint,true);
                if(evidence)text(c,row.optString("detail"),14,PALE,false).setTextIsSelectable(true);
            }
            JSONObject report=r.optJSONObject("report");
            if(evidence && report!=null){
                JSONObject comparison=r.optJSONObject("comparison");
                if(comparison!=null)text(c,comparison.optBoolean("reproduced")?"Replay matched":"Replay did not match",14,PALE,true);
                LinearLayout tools=stack(c,true);
                button(tools,"Replay",MINT,()->verifyProperty(report));
                button(tools,"Save check",PURPLE,()->saveDocument(report.optJSONObject("check").toString(),"Appendix-B-check.json"));
                button(c,"Export report",PURPLE,()->saveDocument(report.toString(),"Appendix-B-report.json"));
            }
            if(item.optString("status").equals("paused"))button(c,"Resume from checkpoint",AMBER,()->ask(q,true));
        }
        if(!evidence && items.length()>0)bottom();
    }
    private void starter(LinearLayout parent,String label,String question){
        TextView v=button(parent,label+"   ↗",INK,()->{
            prompt.setText(question);prompt.setSelection(question.length());prompt.requestFocus();
        });
        v.setGravity(Gravity.CENTER_VERTICAL);
    }
    private void inspect(JSONObject s){
        String source=s.optString("code");
        new AlertDialog.Builder(this).setTitle("Python run").setMessage(s.optString("stdout")+"\n"+s.optString("stderr")+"\n\n"+source)
            .setPositiveButton("Close",null).setNeutralButton("Reuse",(d,i)->{
                prompt.setText("Review this Python script:\n```python\n"+source+"\n```");prompt.requestFocus();
            }).show();
    }
    private void verifyProperty(JSONObject input){
        request(obj("action","check","engine","property","input",input.toString(),"project",pid),
            r->request(obj("action","project","op","open","project",pid),p->{project=(JSONObject)p;page="Evidence";draw();}));
    }
    private void lab(){
        LinearLayout c=card();text(c,"Offline verifier",20,INK,true);
        text(c,"Check arithmetic and number theory claims with Python. No model or key required.",14,PALE,false);
        EditText input=field(c,"Enter a checkable claim","91 is prime. 7 × 8 = 56.");
        button(c,"Check & save  →",MINT,()->request(obj("action","check","engine","python","input",value(input),"project",pid),
            r->request(obj("action","project","op","open","project",pid),p->{project=(JSONObject)p;page="Evidence";draw();})));
        LinearLayout property=card();text(property,"Integer property",20,INK,true);
        text(property,"Python and SQLite check every n in the interval, including both endpoints.",14,PALE,false);
        EditText claim=field(property,"Claim","prime(n*n+n+41)");
        text(property,"First and last n",13,PALE,true);
        LinearLayout bounds=stack(property,true);
        EditText lower=field(bounds,"First","0"),upper=field(bounds,"Last","100");flex(lower);flex(upper);
        text(property,"Negative control · must fail at least once",13,PALE,true);
        EditText control=field(property,"Known false claim","prime(n*n+n+40)");
        CheckBox expect=new CheckBox(this);
        expect.setText("Expect a counterexample");expect.setTextColor(INK);expect.setChecked(true);property.addView(expect);
        button(property,"Check range & save",MINT,()->{
            try{
                verifyProperty(obj("schema","appendix-b/check/v1","claim",value(claim),
                    "lower",Integer.parseInt(value(lower)),"upper",Integer.parseInt(value(upper)),
                    "negative_control",value(control),"require_lean",false,"assumptions","",
                    "expected",expect.isChecked()?"refuted":"supported"));
            }catch(NumberFormatException ex){show("Enter whole numbers for both bounds.");}
        });
        LinearLayout e=card();text(e,"Letter experiment",20,INK,true);
        text(e,"Use the connected model with a known-false control. Up to four candidates. Provider charges may apply.",14,PALE,false);
        EditText word=field(e,"Word","strawberry"),letter=field(e,"Target letter","r");
        button(e,"Run experiment",PURPLE,()->{
            if(key.isEmpty()||model.isEmpty()){configure();return;}
            request(obj("action","run","project",pid,"provider",config(),"mode","letters","word",value(word),"letter",value(letter),
                "adaptive",adapt,"budget",4),res->{
                JSONObject r=((JSONObject)res).optJSONObject("result");
                text(e,r.optString("verdict")+" · "+r.optString("reason"),15,MINT,true);
                text(e,r.optString("candidates"),13,PALE,false).setTextIsSelectable(true);
                request(obj("action","project","op","open","project",pid),snapshot->project=(JSONObject)snapshot);
            });
        });
        LinearLayout d=card();text(d,"Research settings",19,INK,true);
        text(d,"Tap the mode below the chat box to cycle Adaptive, Protocol and Standard. Python runs use an offline worker with a 15 s limit. A successful run does not certify a conclusion.",14,PALE,false);
        if(!model.isEmpty())request(obj("action","state","provider",config()),r->{
            JSONObject state=(JSONObject)r;
            for(String k:new String[]{"curiosity","skepticism","confidence","resolve","strain","surprise","stagnation"}){
                text(d,k+"    "+Math.round(state.optDouble(k)*100)+"%",13,PURPLE,true);
            }
        });
    }
}
