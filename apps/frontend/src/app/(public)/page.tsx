import type { Metadata } from "next";
import Image, { type StaticImageData } from "next/image";
import type { ReactNode } from "react";
import consultorio from "@/assets/landing/consultorio.jpg";
import contato from "@/assets/landing/contato.jpg";
import corredor from "@/assets/landing/corredor.jpg";
import hero from "@/assets/landing/hero.jpg";
import hospital from "@/assets/landing/hospital.jpg";
import laptop from "@/assets/landing/laptop.jpg";
import plantao from "@/assets/landing/plantao.jpg";
import { wrap } from "@/components/site/wrap";
import { LeadForm } from "@/features/lead-form/lead-form";

export const metadata: Metadata = {
  title: { absolute: "Médico com mais de um vínculo: INSS acima do teto" },
  description:
    "Cada vínculo desconta o INSS como se fosse o único. Entenda o teto e peça uma avaliação com advogados parceiros, com sigilo e sem compromisso.",
};

const section = "py-16 md:py-24";

export default function HomePage() {
  return (
    <>
      <Hero />
      <Trust />
      <WhoItIsFor />
      <Ceiling />
      <HowItWorks />
      <Cnis />
      <Ask />
      <Faq />
    </>
  );
}

/* ---------------------------------------------------------------- abertura */

function Hero() {
  return (
    <section aria-labelledby="hero-t" className="relative flex min-h-[600px] items-center bg-brand-800 text-white max-sm:min-h-0">
      <Image
        src={hero}
        alt="Médica no corredor do hospital olhando o celular"
        fill
        loading="eager"
        fetchPriority="high"
        sizes="100vw"
        placeholder="blur"
        className="object-cover object-[70%_30%]"
      />
      <div
        aria-hidden="true"
        className="absolute inset-0 bg-[linear-gradient(90deg,rgba(8,36,64,.92)_0%,rgba(8,36,64,.78)_38%,rgba(8,36,64,.15)_72%,rgba(8,36,64,0)_100%)] max-sm:bg-[linear-gradient(180deg,rgba(8,36,64,.55)_0%,rgba(8,36,64,.92)_55%)]"
      />
      <div className={`${wrap} relative py-[88px] max-sm:pb-12 max-sm:pt-52`}>
        <div className="grid max-w-[600px] gap-6">
          <h1 id="hero-t" className="text-[clamp(34px,4.6vw,58px)] font-extrabold leading-[1.08] tracking-tight">
            Trabalha em mais de um hospital? Você pode estar pagando INSS acima do teto.
          </h1>
          <p className="max-w-[34em] text-[19px] text-[#DCE8F4]">
            Cada vínculo desconta como se fosse o único. Entenda como isso acontece e peça uma
            avaliação com advogados parceiros, com sigilo e sem compromisso.
          </p>
          <div className="flex flex-wrap gap-3">
            <a href="#verificar" className="inline-flex min-h-[52px] items-center rounded-full bg-white px-[26px] font-semibold text-brand-700">
              Verificar meu caso
            </a>
            <a href="#teto" className="inline-flex min-h-[52px] items-center rounded-full px-[26px] font-semibold text-white shadow-[inset_0_0_0_1.5px_rgba(255,255,255,.7)] hover:shadow-[inset_0_0_0_1.5px_#fff]">
              Entender o teto
            </a>
          </div>
        </div>
      </div>
    </section>
  );
}

/* ----------------------------------------------------------- confiança */

const trust: { icon: ReactNode; title: string; text: string }[] = [
  {
    icon: <ScaleIcon />,
    title: "Análise feita por advogados",
    text: "Nosso consultor leva o seu caso a advogados parceiros",
  },
  {
    icon: <LockIcon />,
    title: "Documentos protegidos",
    text: "CNIS enviado por link seguro e guardado criptografado",
  },
  {
    icon: <ShieldIcon />,
    title: "Você controla seus dados",
    text: "Autorizações separadas por canal, revogáveis a qualquer momento (LGPD)",
  },
  {
    icon: <ClockIcon />,
    title: "Resposta sem pressão",
    text: "Sem promessa de valores antes de analisar o seu extrato",
  },
];

function Trust() {
  return (
    <section aria-label="Por que confiar" className="border-b border-line">
      <ul className={`${wrap} grid sm:grid-cols-2 lg:grid-cols-4`}>
        {trust.map((t, i) => (
          <li
            key={t.title}
            className={`flex items-start gap-3.5 py-7 pr-6 max-sm:border-b max-sm:border-line ${i > 0 ? "lg:border-l lg:border-line lg:pl-6" : ""} ${i % 2 === 1 ? "sm:border-l sm:border-line sm:pl-4 lg:pl-6" : ""}`}
          >
            <span className="flex size-11 flex-none items-center justify-center rounded-xl bg-brand-50 text-brand-700">
              {t.icon}
            </span>
            <div>
              <b className="block text-[15.5px] leading-snug">{t.title}</b>
              <span className="mt-0.5 block text-sm leading-normal text-muted">{t.text}</span>
            </div>
          </li>
        ))}
      </ul>
    </section>
  );
}

/* ---------------------------------------------------------- para quem é */

const profiles: { image: StaticImageData; alt: string; title: string; text: string }[] = [
  {
    image: plantao,
    alt: "Equipe médica caminhando pelo corredor do hospital",
    title: "Plantonista em mais de um hospital",
    text: "Plantões fixos e avulsos em instituições diferentes, cada uma descontando o INSS por conta própria.",
  },
  {
    image: hospital,
    alt: "Médico em consultório moderno",
    title: "CLT no hospital e PJ ou autônomo na clínica",
    text: "Carteira assinada em um lugar e recibos ou nota fiscal em outro, somando acima do limite.",
  },
  {
    image: consultorio,
    alt: "Médica em seu consultório",
    title: "Servidor público com consultório",
    text: "Vínculo com o hospital público e atendimento particular ou por convênio no consultório.",
  },
];

function SectionHead({ kicker, title, lead, id }: { kicker: string; title: string; lead?: string; id: string }) {
  return (
    <div className="mb-12 grid max-w-[680px] content-start gap-3">
      <span className="text-[15px] font-semibold text-brand-700">{kicker}</span>
      <h2 id={id} className="text-[clamp(28px,3.2vw,40px)] font-bold leading-tight tracking-tight">
        {title}
      </h2>
      {lead && <p className="text-lg text-muted">{lead}</p>}
    </div>
  );
}

function WhoItIsFor() {
  return (
    <section id="para-quem" aria-labelledby="pq-t" className={section}>
      <div className={wrap}>
        <SectionHead
          id="pq-t"
          kicker="Para quem é"
          title="Situações em que o desconto costuma passar do teto"
          lead="Se você se reconhece em alguma delas, vale conferir o seu extrato do INSS."
        />
        <div className="grid gap-6 sm:grid-cols-2 lg:grid-cols-3">
          {profiles.map((p) => (
            <article key={p.title} className="flex flex-col overflow-hidden rounded-[20px] border border-line bg-white">
              <Image
                src={p.image}
                alt={p.alt}
                sizes="(max-width: 640px) 100vw, (max-width: 1024px) 50vw, 384px"
                placeholder="blur"
                className="aspect-[3/2] w-full object-cover"
              />
              <div className="grid gap-2.5 p-6">
                <h3 className="text-xl font-bold leading-snug tracking-tight">{p.title}</h3>
                <p className="text-[15.5px] text-muted">{p.text}</p>
              </div>
            </article>
          ))}
        </div>
      </div>
    </section>
  );
}

/* --------------------------------------------------------------- o teto */

const facts = [
  {
    title: "Existe um teto mensal",
    text: "O governo define todo ano um valor máximo de contribuição por mês. Ele vale para a soma de tudo o que você recebe.",
  },
  {
    title: "Cada fonte desconta sozinha",
    text: "Hospital, clínica e plantão não conversam entre si. Cada um pode descontar como se fosse o único.",
  },
  {
    title: "O excedente não aumenta a aposentadoria",
    text: "O benefício também é limitado ao teto. O que passou do limite pode ser restituído, se a análise dos advogados confirmar.",
  },
];

function Ceiling() {
  return (
    <section id="teto" aria-labelledby="teto-t" className={`${section} bg-soft`}>
      <div className={`${wrap} grid items-center gap-10 lg:grid-cols-2 lg:gap-16`}>
        <div className="overflow-hidden rounded-3xl max-lg:aspect-[16/10] lg:aspect-[4/5]">
          <Image
            src={corredor}
            alt="Médico caminhando pelo corredor do hospital"
            sizes="(max-width: 1024px) 100vw, 560px"
            placeholder="blur"
            className="size-full object-cover"
          />
        </div>
        <div>
          <span className="text-[15px] font-semibold text-brand-700">O teto do INSS</span>
          <h2 id="teto-t" className="mt-3 text-[clamp(28px,3.2vw,40px)] font-bold leading-tight tracking-tight">
            O limite vale para a soma do que você recebe. O desconto, não.
          </h2>
          <ol className="mt-7 grid gap-5">
            {facts.map((f, i) => (
              <li key={f.title} className="grid grid-cols-[36px_1fr] gap-3.5">
                <span className="flex size-9 items-center justify-center rounded-full bg-brand-700 text-[15px] font-bold text-white">
                  {i + 1}
                </span>
                <div>
                  <h3 className="text-xl font-bold tracking-tight">{f.title}</h3>
                  <p className="mt-1 text-base text-muted">{f.text}</p>
                </div>
              </li>
            ))}
          </ol>
          <CeilingChart />
        </div>
      </div>
    </section>
  );
}

function CeilingChart() {
  const bars = [
    { label: "Hospital A", over: 0 },
    { label: "+ Hospital B", over: 38 },
    { label: "+ Plantões", over: 62 },
  ];
  return (
    <figure
      className="mt-8 rounded-[18px] border border-line bg-white px-6 py-5"
      aria-label="Exemplo ilustrativo: com um hospital o desconto chega ao teto; somando outro hospital e plantões, parte fica acima do teto"
    >
      <figcaption className="mb-3.5 flex justify-between gap-3 text-sm font-semibold">
        Descontos de INSS no mês <span className="font-medium text-muted">Exemplo ilustrativo</span>
      </figcaption>
      <div aria-hidden="true" className="relative grid h-[150px] grid-cols-3 items-end gap-[18px] border-b border-line">
        <span className="absolute inset-x-0 bottom-20 border-t-2 border-dashed border-ink">
          <span className="absolute -top-6 right-0 rounded bg-ink px-2 py-0.5 text-xs font-bold text-white">TETO</span>
        </span>
        {bars.map((b) => (
          <div key={b.label} className="flex flex-col justify-end">
            {b.over > 0 && (
              <b
                style={{ height: b.over }}
                className="block rounded-t-lg bg-[repeating-linear-gradient(135deg,#D9582B_0_7px,#E57E58_7px_14px)]"
              />
            )}
            <i className={`block h-20 bg-[#A9C6E3] ${b.over ? "" : "rounded-t-lg"}`} />
          </div>
        ))}
      </div>
      <div aria-hidden="true" className="mt-2 grid grid-cols-3 gap-[18px] text-center text-[13px] text-muted">
        {bars.map((b) => (
          <span key={b.label}>{b.label}</span>
        ))}
      </div>
      <div className="mt-3.5 flex flex-wrap gap-[18px] text-[13px] text-muted">
        <span className="flex items-center gap-1.5"><i className="inline-block size-3 rounded-[3px] bg-[#A9C6E3]" />Até o teto</span>
        <span className="flex items-center gap-1.5"><i className="inline-block size-3 rounded-[3px] bg-signal" />Acima do teto</span>
      </div>
    </figure>
  );
}

/* ------------------------------------------------------- como funciona */

const steps: { icon: ReactNode; title: string; text: string }[] = [
  { icon: <ChatIcon />, title: "Você pede informações", text: "Preenche um formulário de 1 minuto e escolhe por onde quer ser contatado." },
  { icon: <PersonIcon />, title: "O consultor fala com você", text: "Pelo WhatsApp: algumas perguntas sobre seus vínculos e o período que você quer verificar." },
  { icon: <UploadIcon />, title: "Você envia o CNIS", text: "Mostramos como baixar o extrato no Meu INSS em poucos passos." },
  { icon: <ScaleIcon size={26} />, title: "Advogados analisam", text: "Advogados parceiros avaliam o seu caso, e você recebe a resposta com clareza: se há ou não o que recuperar." },
];

function HowItWorks() {
  return (
    <section id="como-funciona" aria-labelledby="cf-t" className={section}>
      <div className={wrap}>
        <SectionHead id="cf-t" kicker="Como funciona" title="Quatro etapas, e você decide cada uma" />
        <ol className="grid gap-x-6 gap-y-9 sm:grid-cols-2 lg:grid-cols-4">
          {steps.map((s, i) => (
            <li key={s.title} className="relative grid content-start gap-3">
              <span className="relative z-10 flex size-14 items-center justify-center rounded-2xl bg-brand-50 text-brand-700">
                {s.icon}
              </span>
              {i < steps.length - 1 && (
                <span aria-hidden="true" className="absolute left-[68px] right-[-12px] top-7 hidden border-t-2 border-dashed border-[#BBD0E6] lg:block" />
              )}
              <span className="text-[13.5px] font-semibold text-brand-700">Etapa {i + 1}</span>
              <h3 className="text-xl font-bold tracking-tight">{s.title}</h3>
              <p className="text-[15.5px] text-muted">{s.text}</p>
            </li>
          ))}
        </ol>
        <p className="mt-10 flex items-start gap-3.5 rounded-2xl bg-brand-50 px-[22px] py-5 text-[15px] text-[#2B425B]">
          <InfoIcon />
          <span>
            A TetoMed não é escritório de advocacia. Nosso consultor organiza o atendimento e os
            documentos; a análise jurídica e qualquer conclusão são de advogados parceiros. Ninguém
            aqui promete resultado.
          </span>
        </p>
      </div>
    </section>
  );
}

/* ------------------------------------------------------------------ CNIS */

const cnisSteps = [
  { title: "Entre no Meu INSS com o gov.br", text: "App gratuito na App Store e no Google Play." },
  { title: "Busque por “CNIS”", text: "Escolha “Extrato de Contribuições (CNIS)”." },
  { title: "Toque em “Baixar Documento”", text: "O botão fica no fim da lista de vínculos." },
  { title: "Escolha “Vínculos, contribuições e remunerações”", text: "Só esse extrato mostra o salário de cada vínculo, mês a mês.", key: true },
  { title: "Salve o PDF completo", text: "Você vai enviá-lo pelo link seguro, depois de pedir informações." },
];

function Cnis() {
  return (
    <section aria-labelledby="cnis-t" className="pb-16 md:pb-24">
      <div className={`${wrap} grid items-start gap-10 lg:grid-cols-[1.05fr_1fr] lg:gap-16`}>
        <div className="relative overflow-hidden rounded-3xl">
          <Image
            src={laptop}
            alt="Médica usando o notebook"
            sizes="(max-width: 1024px) 100vw, 600px"
            placeholder="blur"
            className="aspect-[4/3] w-full object-cover"
          />
          <p className="absolute inset-x-5 bottom-5 flex gap-3 rounded-[14px] bg-white px-[18px] py-4 text-[14.5px] shadow-[0_10px_30px_rgba(10,52,89,.18)]">
            <WarnIcon />
            <span>
              <b className="text-signal">O erro mais comum:</b> baixar o extrato sem as
              remunerações. Sem elas, não dá para ver o valor de cada vínculo.
            </span>
          </p>
        </div>
        <div>
          <span className="text-[15px] font-semibold text-brand-700">Antes de tudo</span>
          <h2 id="cnis-t" className="mt-3 text-[clamp(28px,3.2vw,40px)] font-bold leading-tight tracking-tight">
            Como baixar o seu CNIS em 5 passos
          </h2>
          <p className="mt-3.5 text-lg text-muted">
            É o extrato do INSS com todos os seus vínculos e salários, mês a mês. Leva poucos
            minutos no app Meu INSS.
          </p>
          <ol className="mt-7 border-t border-line">
            {cnisSteps.map((s, i) => (
              <li
                key={s.title}
                className={`grid grid-cols-[40px_1fr] gap-3.5 py-[18px] ${s.key ? "-mx-4 rounded-xl bg-brand-50 px-4" : "border-b border-line"}`}
              >
                <span className="text-xl font-extrabold text-brand-700">{i + 1}</span>
                <div>
                  <b className="block font-semibold">{s.title}</b>
                  <span className="text-[15px] text-muted">{s.text}</span>
                </div>
              </li>
            ))}
          </ol>
        </div>
      </div>
    </section>
  );
}

/* ------------------------------------------------------------- formulário */

function Ask() {
  return (
    <section id="verificar" aria-labelledby="ask-t" className={`${section} bg-brand-800 text-white`}>
      <div className={`${wrap} grid items-start gap-10 lg:grid-cols-[.9fr_1.1fr] lg:gap-14`}>
        <div className="grid gap-[18px]">
          <span className="text-[15px] font-semibold text-[#9CC3EA]">Verificar meu caso</span>
          <h2 id="ask-t" className="text-[clamp(28px,3.2vw,40px)] font-bold leading-tight tracking-tight">
            Fale com a gente. Leva um minuto.
          </h2>
          <p className="text-[#C9DAEA]">
            Usamos seus dados só para responder a esta solicitação. Você escolhe por onde quer ser
            contatado e pode revogar qualquer autorização quando quiser.
          </p>
          <Image
            src={contato}
            alt="Médica ao telefone com um caderno de anotações"
            sizes="(max-width: 1024px) 100vw, 500px"
            placeholder="blur"
            className="mt-3 aspect-[4/3] w-full rounded-[20px] object-cover max-lg:hidden"
          />
        </div>
        <LeadForm />
      </div>
    </section>
  );
}

/* --------------------------------------------------------------- dúvidas */

const faq = [
  {
    q: "Quanto eu posso receber?",
    a: "Não dá para saber antes de analisar o seu CNIS. Cada caso é diferente, e desconfie de quem promete valores antes dessa análise.",
  },
  {
    q: "Quem faz a análise?",
    a: "Advogados parceiros. O nosso consultor organiza o atendimento e os documentos, mas não é advogado; a análise jurídica é só dos advogados. Se quiser saber quem são, é só pedir.",
  },
  {
    q: "Meus documentos ficam seguros?",
    a: "Sim. O CNIS é enviado por link protegido e guardado criptografado. Só quem atende você tem acesso, e cada acesso fica registrado.",
  },
  {
    q: "Posso cancelar as autorizações depois?",
    a: "Sim, a qualquer momento, pelo link que você recebe por e-mail ou pedindo à nossa equipe. Cada canal (e-mail, WhatsApp) é autorizado e cancelado separadamente.",
  },
];

function Faq() {
  return (
    <section id="duvidas" aria-labelledby="faq-t" className={section}>
      <div className={`${wrap} grid gap-10 lg:grid-cols-[.8fr_1.2fr] lg:gap-16`}>
        <SectionHead
          id="faq-t"
          kicker="Dúvidas frequentes"
          title="O que os médicos mais perguntam"
          lead="Não encontrou sua dúvida? Pergunte no formulário que respondemos."
        />
        <div>
          {faq.map((item, i) => (
            <details key={item.q} open={i === 0} className={`group border-b border-line py-[22px] ${i === 0 ? "border-t" : ""}`}>
              <summary className="flex cursor-pointer list-none justify-between gap-4 text-lg font-semibold">
                {item.q}
                <svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" aria-hidden="true" className="flex-none text-brand-700 transition-transform group-open:rotate-180">
                  <path d="M6 9l6 6 6-6" />
                </svg>
              </summary>
              <p className="mt-3 max-w-[40em] text-muted">{item.a}</p>
            </details>
          ))}
        </div>
      </div>
    </section>
  );
}

/* ----------------------------------------------------------------- ícones */

function Svg({ size = 22, children }: { size?: number; children: ReactNode }) {
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true" className="flex-none">
      {children}
    </svg>
  );
}
function ScaleIcon({ size }: { size?: number }) {
  return <Svg size={size}><path d="M12 3v18M5 7h14M7 7l-3 7a3 3 0 0 0 6 0zM17 7l-3 7a3 3 0 0 0 6 0z" /></Svg>;
}
function LockIcon() {
  return <Svg><rect x="5" y="11" width="14" height="10" rx="2" /><path d="M8 11V8a4 4 0 0 1 8 0v3" /></Svg>;
}
function ShieldIcon() {
  return <Svg><path d="M12 3l8 3v6c0 4.5-3.4 8.3-8 9-4.6-.7-8-4.5-8-9V6z" /><path d="M9 12l2 2 4-4" /></Svg>;
}
function ClockIcon() {
  return <Svg><circle cx="12" cy="12" r="9" /><path d="M12 7v5l3 2" /></Svg>;
}
function ChatIcon() {
  return <Svg size={26}><path d="M4 5h16v11H8l-4 4z" /></Svg>;
}
function PersonIcon() {
  return <Svg size={26}><circle cx="12" cy="8" r="4" /><path d="M4 21a8 8 0 0 1 16 0" /></Svg>;
}
function UploadIcon() {
  return <Svg size={26}><path d="M14 3H7a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V8z" /><path d="M14 3v5h5M12 18v-6M9 15l3-3 3 3" /></Svg>;
}
function InfoIcon() {
  return <Svg><circle cx="12" cy="12" r="9" /><path d="M12 8v5M12 16h.01" /></Svg>;
}
function WarnIcon() {
  return (
    <span className="text-signal">
      <Svg><path d="M12 3l10 18H2z" /><path d="M12 10v4M12 17h.01" /></Svg>
    </span>
  );
}
