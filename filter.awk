BEGIN {
    RS = "\n"
    if (policy == "known-ai") {
        while ((result = getline email < registry) > 0) {
            sub(/\r$/, "", email)
            known[tolower(email)] = 1
        }
        if (result < 0) exit 1
        close(registry)
    }
}
{
    raw[NR] = $0 RT
    line = $0
    sub(/\r$/, "", line)
    if (tolower(line) ~ /^co-authored-by[ \t]*:/) {
        record = NR
        coauthor[record] = 1
        value[record] = line
        sub(/^[^:]*:[ \t]*/, "", value[record])
    } else if (line ~ /^[ \t]+[^ \t]/ && record) {
        value[record] = value[record] " " line
    } else {
        record = 0
    }
    owner[NR] = record
}
END {
    for (i = 1; i <= NR; i++) {
        if (!coauthor[i]) continue
        remove[i] = policy == "all"
        identity = value[i]
        if (identity ~ /<[^<> \t]+>[ \t]*$/) {
            sub(/^.*</, "", identity)
            sub(/>[ \t]*$/, "", identity)
            if (known[tolower(identity)]) remove[i] = 1
        }
    }
    for (i = 1; i <= NR; i++) {
        if (!remove[owner[i]])
            printf "%s", raw[i]
    }
}
