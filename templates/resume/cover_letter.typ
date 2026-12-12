// Kosply cover letter. Data comes from data.json written by the renderer.
#let d = json("data.json")

#set document(title: d.name + " - Cover letter")
#set page(paper: "a4", margin: (x: 2cm, y: 2cm))
#set text(font: ("Inter", "Helvetica Neue", "Helvetica", "Arial", "Liberation Sans"), size: 10.5pt)
#set par(justify: true, leading: 0.65em, spacing: 1em)

#text(size: 16pt, weight: "bold", d.name) \
#d.contact.join("  •  ")

#v(1em)
#d.date

#v(0.5em)
Hiring Team, #d.company \
Re: #d.role

#for p in d.paragraphs [
  #p
]

Sincerely, \
#d.name
