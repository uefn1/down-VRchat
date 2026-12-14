package main

import (
 "encoding/json"
 "flag"
 "fmt"
 "image"
 "image/png"
 "os"
 "path/filepath"
 "runtime"
 "sync"
)

type Job struct {
 RawFile string `json:"raw_file"`
 PNGFile string `json:"png_file"`
 PathID int64 `json:"path_id"`
 Name string `json:"name"`
 Width int `json:"width"`
 Height int `json:"height"`
}
type Input struct {
 SourceFile string `json:"source_file"`
 Texture2DObjects int `json:"texture2d_objects"`
 ExtractionSkipped int `json:"extraction_skipped"`
 Jobs []Job `json:"jobs"`
}
type Result struct {
 File string `json:"file"`
 PathID int64 `json:"path_id"`
 Name string `json:"name"`
 Width int `json:"width"`
 Height int `json:"height"`
 Bytes int64 `json:"bytes"`
}
func encodeOne(dir string, j Job) (Result,error) {
 if j.Width<=0 || j.Height<=0 || int64(j.Width)*int64(j.Height)>268435456 { return Result{},fmt.Errorf("invalid dimensions %dx%d",j.Width,j.Height) }
 raw,err:=os.ReadFile(filepath.Join(dir,filepath.Base(j.RawFile))); if err!=nil{return Result{},err}
 if len(raw)!=j.Width*j.Height*4{return Result{},fmt.Errorf("RGBA byte count mismatch: got %d want %d",len(raw),j.Width*j.Height*4)}
 img:=image.NewRGBA(image.Rect(0,0,j.Width,j.Height)); copy(img.Pix,raw)
 path:=filepath.Join(dir,filepath.Base(j.PNGFile)); f,err:=os.Create(path); if err!=nil{return Result{},err}
 err=png.Encode(f,img); closeErr:=f.Close(); if err!=nil{return Result{},err}; if closeErr!=nil{return Result{},closeErr}
 info,err:=os.Stat(path); if err!=nil{return Result{},err}
 if err=os.Remove(filepath.Join(dir,filepath.Base(j.RawFile))); err!=nil{return Result{},err}
 return Result{filepath.Base(j.PNGFile),j.PathID,j.Name,j.Width,j.Height,info.Size()},nil
}
func main() {
 inputPath:=flag.String("input","textures/texture-jobs.json","job manifest")
 dir:=flag.String("output-dir","textures","output directory")
 workers:=flag.Int("workers",runtime.GOMAXPROCS(0),"parallel PNG encoders")
 flag.Parse()
 b,err:=os.ReadFile(*inputPath); if err!=nil{fatal(err)}
 var in Input; if err=json.Unmarshal(b,&in); err!=nil{fatal(err)}
 if *workers<1{*workers=1}; if *workers>len(in.Jobs){*workers=len(in.Jobs)}
 type task struct{i int;j Job}; type answer struct{i int;r Result;e error}
 tasks:=make(chan task); answers:=make(chan answer)
 var wg sync.WaitGroup
 for w:=0;w<*workers;w++ { wg.Add(1); go func(){defer wg.Done(); for t:=range tasks {r,e:=encodeOne(*dir,t.j); answers<-answer{t.i,r,e}}}() }
 go func(){for i,j:=range in.Jobs{tasks<-task{i,j}};close(tasks);wg.Wait();close(answers)}()
 results:=make([]Result,len(in.Jobs)); failures:=[]string{}; done:=0
 for a:=range answers {if a.e!=nil{failures=append(failures,fmt.Sprintf("path_id=%d: %v",in.Jobs[a.i].PathID,a.e));continue};results[a.i]=a.r;done++;if done%50==0{fmt.Printf("PNG encoded: %d\n",done)}}
 manifest:=map[string]interface{}{"source_file":in.SourceFile,"texture2d_objects":in.Texture2DObjects,
  "extraction_skipped":in.ExtractionSkipped,"png_encode_failed":len(failures),"extracted_pngs":done,
  "skipped":in.ExtractionSkipped+len(failures),"workers":*workers,"textures":results,"errors":failures}
 out,err:=os.Create(filepath.Join(*dir,"textures-manifest.json"));if err!=nil{fatal(err)}
 enc:=json.NewEncoder(out);enc.SetIndent("","  ");if err=enc.Encode(manifest);err!=nil{fatal(err)};if err=out.Close();err!=nil{fatal(err)}
 fmt.Printf("Complete: encoded=%d failed=%d workers=%d\n",done,len(failures),*workers)
 if done==0{fatal(fmt.Errorf("no PNG files were created"))}
}
func fatal(err error){fmt.Fprintln(os.Stderr,err);os.Exit(1)}
