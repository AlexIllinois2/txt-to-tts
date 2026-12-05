use txt_annotate_rs::data;
fn main() {
    let d = data::load(std::path::Path::new("data"));
    for w in ["没落", "没", "也", "不恶", "你"] {
        let idx = d.sorted_words.partition_point(|x| x.as_ref() < w);
        let prefix = idx < d.sorted_words.len() && d.sorted_words[idx].starts_with(w);
        println!("{w}: in_dict={} is_prefix={} next={:?}", d.phrases.contains_key(w), prefix, d.sorted_words.get(idx).map(|s| &**s));
    }
}
