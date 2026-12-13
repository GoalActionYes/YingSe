// Shared wording and answer validation. No method names, votes, or remote requests.
window.FORM = {
  version:"yingse-course-1",
  prior:["未看过","已看过","说不准"],
  questions:[
    ["风格","哪边更接近参考图的色彩氛围？"],
    ["自然","哪边整体看起来更自然？"],
    ["人物","哪边肤色看起来更自然？"],
    ["协调","哪边人物与环境更协调？"],
    ["明暗","哪边的亮部和暗部细节保留得更好？"],
    ["偏色","哪边有明显偏色、过曝或死黑？",true],
    ["过弱","哪边几乎没有传递参考的风格？",true],
    ["交付","如果今天交片，你倾向用哪边？"]
  ],
  answers(bad) {
    return ["左","右",...(bad?["都有","都没有"]:["平局"]),"无法判断","不适用"];
  },
  save(blob,file) {
    const url=URL.createObjectURL(blob), a=document.createElement('a');
    a.href=url;
    a.download=file;
    document.body.appendChild(a);
    a.click();
    a.remove();
    setTimeout(()=>URL.revokeObjectURL(url),3000);
  }
};
