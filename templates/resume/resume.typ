// Kosply resume: single column, one page. Data comes from data.json written by the renderer.
#let d = json("data.json")

#set document(title: d.name + " - Resume")
#set page(paper: "a4", margin: (x: 1.5cm, y: 1.2cm))
#set text(font: ("Inter", "Helvetica Neue", "Helvetica", "Arial", "Liberation Sans"), size: 10pt)
#set par(justify: false, leading: 0.55em, spacing: 0.6em)
#set list(indent: 0.4em, body-indent: 0.5em, spacing: 0.45em)

#let section(title) = {
  v(0.5em)
  text(weight: "bold", size: 10.5pt, tracking: 0.04em, upper(title))
  v(-0.45em)
  line(length: 100%, stroke: 0.5pt + gray)
  v(-0.1em)
}

#let entry(left, right) = grid(
  columns: (1fr, auto),
  text(weight: "bold", left), text(fill: rgb("#555555"), right),
)

#align(center)[
  #text(size: 18pt, weight: "bold", d.name)
  #v(-0.6em)
  #text(size: 9pt, d.contact.join("  •  "))
]

#if d.skills.len() > 0 {
  section("Skills")
  for g in d.skills [
    *#g.label:* #g.items.join(", ") \
  ]
}

#if d.experience.len() > 0 {
  section("Experience")
  for e in d.experience {
    entry(e.role + ", " + e.company, e.dates)
    list(..e.bullets)
  }
}

#if d.projects.len() > 0 {
  section("Projects")
  for p in d.projects {
    entry(p.name, if p.link != "" { link(p.link)[#p.link.replace("https://", "")] } else { [] })
    list(..p.bullets)
  }
}

#section("Education")
#for e in d.education {
  entry(e.degree + ", " + e.institution, e.dates)
  if e.cgpa != none [CGPA: #e.cgpa]
}

#if d.achievements.len() > 0 or d.certifications.len() > 0 {
  section("Achievements and Certifications")
  list(..(d.achievements + d.certifications))
}
