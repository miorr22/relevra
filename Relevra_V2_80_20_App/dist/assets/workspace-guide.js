const instructions = {
  screen: {
    role: "candidate",
    heading: ["How to check your resume", "Cara menyemak resume anda"],
    steps: [
      [
        ["Add your resume", "Masukkan resume anda"],
        ["Upload a PDF or DOCX, or paste the resume text.", "Muat naik fail PDF atau DOCX, atau tampal teks resume."],
      ],
      [
        ["Add the job description", "Masukkan deskripsi kerja"],
        ["Paste the full job description. The job title is optional.", "Tampal deskripsi kerja penuh. Ruangan jawatan adalah pilihan."],
      ],
      [
        ["Check your match", "Semak padanan anda"],
        ["Select Analyze match to see your score and suggested improvements.", "Pilih Analisis padanan untuk lihat skor dan cadangan penambahbaikan."],
      ],
    ],
  },
  rank: {
    role: "recruiter",
    heading: ["How to rank candidates", "Cara menyusun pemeringkatan calon"],
    steps: [
      [
        ["Add candidate resumes", "Masukkan resume calon"],
        ["Upload up to 20 PDF or DOCX resumes.", "Muat naik sehingga 20 resume dalam format PDF atau DOCX."],
      ],
      [
        ["Add one job description", "Masukkan satu deskripsi kerja"],
        ["Paste the same job description to compare all candidates for one role.", "Tampal satu deskripsi kerja untuk membandingkan semua calon bagi jawatan yang sama."],
      ],
      [
        ["Review the ranking", "Semak pemeringkatan"],
        ["Select Screen & rank, then open a candidate’s result to review the evidence.", "Pilih Semak & susun, kemudian buka keputusan calon untuk menyemak bukti."],
      ],
    ],
  },
};

export function WorkflowGuide({ createElement: element, translate, kind }) {
  const { role, heading, steps } = instructions[kind];
  const headingId = `workflow-guide-${kind}`;

  return element("section", {
    className: "workflow-guide",
    "data-workflow-role": role,
    "aria-labelledby": headingId,
  },
  element("h2", { id: headingId }, translate(...heading)),
  element("ol", { className: "workflow-guide-steps" }, steps.map(([title, detail], index) =>
    element("li", { key: title[0] },
      element("span", { className: "workflow-guide-number", "aria-hidden": true }, index + 1),
      element("div", null,
        element("strong", null, translate(...title)),
        element("p", null, translate(...detail)),
      ),
    ),
  )));
}
