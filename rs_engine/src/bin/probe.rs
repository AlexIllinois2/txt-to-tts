use txt_annotate_rs::data;
fn main() {
    let d = data::load(std::path::Path::new("data"));
    for w in ["冯博", "冯", "着眼", "着", "睛", "红", "眼睛", "以为", "兴致勃勃", "兴致", "没落下", "红着眼睛", "跳下来", "恶", "恶心"] {
        let idx = d.sorted_words.partition_point(|x| x.as_ref() < w);
        let prefix = idx < d.sorted_words.len() && d.sorted_words[idx].starts_with(w);
        println!("{w}: in_dict={} is_prefix={} next={:?}", 
            d.phrases.contains_key(w), prefix,
            d.sorted_words.get(idx).map(|s| &**s));
    }
}
