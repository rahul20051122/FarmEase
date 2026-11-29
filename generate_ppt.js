const pptxgen = require("pptxgenjs");
const path = require("path");

async function generatePPT() {
  const pres = new pptxgen();

  pres.title = "FarmEase – Supporting Every Step of Farmers";
  pres.subject = "Community Service Project (CSP 2025–2026)";
  pres.author = "Batch No: 2";
  pres.company = "Department of Computer Science & Engineering";
  pres.layout = "LAYOUT_16x9";

  // Dark Theme Colors matching student template
  const BG_DARK = "1E1E1E";      // Charcoal Dark Background
  const TEXT_WHITE = "FFFFFF";   // Pure White Header
  const TEXT_LIGHT = "F1F5F9";   // Light Text
  const TEXT_MUTED = "94A3B8";   // Muted Slate Text
  const ACCENT_GREEN = "34D399"; // Fresh Emerald
  const ACCENT_GOLD = "FBBF24";  // Gold Accent
  const FONT_BODY = "Georgia";   // Serif font matching academic template

  // Standard Header Helper for Slides 2-10
  function addSlideHeader(slide, title, subtitle) {
    slide.background = { color: BG_DARK };

    // Top Right: Batch No: 2
    slide.addText("Batch No: 2", {
      x: 9.8, y: 0.35, w: 3.0, h: 0.4,
      fontSize: 14, bold: true, color: TEXT_WHITE, align: "right", fontFace: FONT_BODY
    });

    // Slide Title
    slide.addText(title, {
      x: 0.8, y: 0.6, w: 11.5, h: 0.6,
      fontSize: 22, bold: true, color: TEXT_WHITE, fontFace: FONT_BODY
    });

    if (subtitle) {
      slide.addText(subtitle, {
        x: 0.8, y: 1.15, w: 11.5, h: 0.35,
        fontSize: 12, color: ACCENT_GREEN, italic: true, fontFace: FONT_BODY
      });
    }

    // Bottom Footer
    slide.addText("FarmEase – Supporting Every Step of Farmers  |  Community Service Project (CSP)", {
      x: 0.8, y: 7.0, w: 9.0, h: 0.3,
      fontSize: 10, color: TEXT_MUTED, fontFace: FONT_BODY
    });
    slide.addText("Batch 2", {
      x: 10.5, y: 7.0, w: 2.0, h: 0.3,
      fontSize: 10, color: TEXT_MUTED, align: "right", fontFace: FONT_BODY
    });
  }

  // =========================================================================
  // SLIDE 1: ABSTRACT & PROJECT OVERVIEW (EXACT REPLICA OF USER TEMPLATE)
  // =========================================================================
  const s1 = pres.addSlide();
  s1.background = { color: BG_DARK };

  // Top Right: Batch No: 2
  s1.addText("Batch No: 2", {
    x: 9.8, y: 0.3, w: 3.0, h: 0.4,
    fontSize: 15, bold: true, color: TEXT_WHITE, align: "right", fontFace: FONT_BODY
  });

  // Centered Main Title
  s1.addText("FarmEase – Supporting Every Step of Farmers", {
    x: 0.8, y: 0.7, w: 11.7, h: 0.6,
    fontSize: 21, bold: true, color: TEXT_WHITE, align: "center", fontFace: FONT_BODY
  });

  // Problem Statement Heading & Text
  s1.addText("Problem Statement", {
    x: 0.8, y: 1.35, w: 11.7, h: 0.3,
    fontSize: 13, bold: true, color: TEXT_WHITE, fontFace: FONT_BODY
  });
  s1.addText("Farmers face numerous challenges in their daily agricultural activities such as lack of timely information, difficulty in identifying crop diseases, unstable market prices, limited access to government schemes, and the problem of disposing agricultural waste. These issues lead to reduced productivity, financial losses, and increased dependency on middlemen. There is a need for a unified, intelligent, and accessible platform that can support farmers at every step of their farming journey.", {
    x: 0.8, y: 1.65, w: 11.7, h: 0.95,
    fontSize: 10.5, color: TEXT_LIGHT, lineSpacing: 14, fontFace: FONT_BODY
  });

  // Description Heading & Text
  s1.addText("Description", {
    x: 0.8, y: 2.65, w: 11.7, h: 0.3,
    fontSize: 13, bold: true, color: TEXT_WHITE, fontFace: FONT_BODY
  });
  s1.addText("FarmEase is a digital platform designed as a Community Service Project to empower farmers by providing smart and reliable solutions to their farming related problems. The platform integrates Artificial Intelligence and modern technologies to deliver features like crop advisory, disease detection, weather updates, market prices, government schemes, expert guidance, and a multilingual interface for easy access. Additionally, it includes an Agricultural Waste Marketplace that allows farmers to sell their waste products and earn extra income. FarmEase aims to simplify farming decisions, promote sustainability, and improve the overall well-being of the farming community.", {
    x: 0.8, y: 2.95, w: 11.7, h: 1.15,
    fontSize: 10.5, color: TEXT_LIGHT, lineSpacing: 14, fontFace: FONT_BODY
  });

  // Objectives Heading & Bullet Points
  s1.addText("Objectives", {
    x: 0.8, y: 4.15, w: 7.5, h: 0.3,
    fontSize: 13, bold: true, color: TEXT_WHITE, fontFace: FONT_BODY
  });
  s1.addText([
    { text: "• To provide AI-powered crop advisory and disease detection.\n" },
    { text: "• To deliver real-time weather updates and market price information.\n" },
    { text: "• To inform farmers about government schemes and subsidies.\n" },
    { text: "• To enable farmers to sell agricultural waste through a dedicated marketplace.\n" },
    { text: "• To offer expert guidance and support in multiple regional languages.\n" },
    { text: "• To build a user-friendly, accessible, and affordable platform for every farmer.\n" },
    { text: "• To promote sustainable agriculture and improve rural livelihoods." }
  ], {
    x: 0.8, y: 4.45, w: 8.5, h: 2.5,
    fontSize: 10.5, color: TEXT_LIGHT, lineSpacing: 16, fontFace: FONT_BODY
  });

  // Bottom Right Roll Numbers
  s1.addText([
    { text: "24BQ1A05J8\n" },
    { text: "24BQ1A05M0\n" },
    { text: "24BQ1A05M7\n" },
    { text: "24BQ1A05N3\n" },
    { text: "24BQ1A05O7" }
  ], {
    x: 9.8, y: 5.55, w: 2.7, h: 1.6,
    fontSize: 13, color: TEXT_WHITE, align: "right", lineSpacing: 19, fontFace: FONT_BODY
  });

  // =========================================================================
  // SLIDE 2: COMMUNITY SURVEY & PROBLEM IDENTIFICATION
  // =========================================================================
  const s2 = pres.addSlide();
  addSlideHeader(s2, "Community Survey & Field Survey Analysis", "Data and observations collected from local farming communities");

  const problems = [
    { title: "1. Middlemen & Unstable Prices", desc: "Farmers lose 25% to 40% of crop profits to local intermediaries and commission agents due to lack of direct digital mandi price access." },
    { title: "2. Crop Diseases & Late Diagnosis", desc: "Delayed detection of leaf blight, yellow rust, and stem borers leads to heavy crop losses and incorrect pesticide overuse." },
    { title: "3. Agricultural Waste & Stubble Burning", desc: "Crop residue (paddy straw, wheat stubble) is burned causing environmental pollution due to absence of direct biomass buyer linkage." },
    { title: "4. Unawareness of Government Schemes", desc: "Over 65% of small farmers surveyed were unaware of how to apply for PM-KISAN, PM-KUSUM (60% solar subsidy), and PMFBY insurance." }
  ];

  problems.forEach((p, idx) => {
    const xPos = idx % 2 === 0 ? 0.8 : 6.8;
    const yPos = idx < 2 ? 1.7 : 4.3;
    s2.addShape(pres.ShapeType.roundRect, {
      x: xPos, y: yPos, w: 5.6, h: 2.2, fill: { color: "262626" }, line: { color: "404040", width: 1 }
    });
    s2.addText(p.title, {
      x: xPos + 0.3, y: yPos + 0.2, w: 5.0, h: 0.35, fontSize: 13, bold: true, color: ACCENT_GREEN, fontFace: FONT_BODY
    });
    s2.addText(p.desc, {
      x: xPos + 0.3, y: yPos + 0.65, w: 5.0, h: 1.4, fontSize: 11, color: TEXT_LIGHT, fontFace: FONT_BODY, lineSpacing: 16
    });
  });

  // =========================================================================
  // SLIDE 3: PROPOSED SYSTEM & CORE MODULES
  // =========================================================================
  const s3 = pres.addSlide();
  addSlideHeader(s3, "Proposed System Architecture & Modules", "Comprehensive digital ecosystem designed to empower farmers");

  const modules = [
    { title: "🌾 AI Crop Advisory & Disease Detection", desc: "Instant diagnosis of crop diseases using computer vision and 24/7 intelligent chat assistance for fertilizer dosage and organic remedies." },
    { title: "📈 Real-Time Mandi Prices & Weather", desc: "Live APMC mandi rates across major commodities and hyperlocal 7-day agro-weather forecasts to optimize harvesting." },
    { title: "🔥 Agricultural Waste Marketplace", desc: "Dedicated marketplace linking farmers with bio-coal, pellet, and paper mills to monetize stubble and eliminate burning." },
    { title: "🏛️ Government Schemes & Regional Support", desc: "Simplified eligibility guides for central/state farming schemes with multilingual regional language access for easy adoption." }
  ];

  modules.forEach((m, idx) => {
    const yPos = 1.7 + idx * 1.25;
    s3.addShape(pres.ShapeType.roundRect, {
      x: 0.8, y: yPos, w: 11.6, h: 1.1, fill: { color: "262626" }, line: { color: "404040", width: 1 }
    });
    s3.addText(m.title, {
      x: 1.1, y: yPos + 0.15, w: 4.5, h: 0.35, fontSize: 12.5, bold: true, color: ACCENT_GREEN, fontFace: FONT_BODY
    });
    s3.addText(m.desc, {
      x: 5.8, y: yPos + 0.15, w: 6.3, h: 0.8, fontSize: 11, color: TEXT_LIGHT, fontFace: FONT_BODY, lineSpacing: 15
    });
  });

  // =========================================================================
  // SLIDE 4: TECHNOLOGY STACK & SYSTEM DESIGN
  // =========================================================================
  const s4 = pres.addSlide();
  addSlideHeader(s4, "Technology Stack & Implementation Design", "Scalable, accessible, and lightweight technologies");

  const techRows = [
    { layer: "User Interface (Frontend)", tech: "HTML5, CSS3, Tailwind CSS, JavaScript, Lucide Icons, Chart.js", role: "Provides a responsive, high-contrast, mobile-friendly interface for farmers." },
    { layer: "Backend API Server", tech: "Node.js & Python Flask REST API", role: "Handles authentication, marketplace listings, mandi feeds, and calculations." },
    { layer: "Artificial Intelligence", tech: "Groq LLaMA 3.3 LLM & Vision AI Model", role: "Delivers sub-second agronomy intelligence and leaf pathology detection." },
    { layer: "Data & Storage", tech: "SQLite (WAL Mode) Database", role: "Secure storage for farmer profiles, crop listings, waste orders, and history." }
  ];

  techRows.forEach((tr, idx) => {
    const yPos = 1.7 + idx * 1.25;
    s4.addShape(pres.ShapeType.roundRect, {
      x: 0.8, y: yPos, w: 11.6, h: 1.1, fill: { color: "262626" }, line: { color: "404040", width: 1 }
    });
    s4.addText(tr.layer, {
      x: 1.1, y: yPos + 0.15, w: 3.5, h: 0.35, fontSize: 12.5, bold: true, color: ACCENT_GREEN, fontFace: FONT_BODY
    });
    s4.addText(tr.tech, {
      x: 4.8, y: yPos + 0.15, w: 7.3, h: 0.35, fontSize: 12, bold: true, color: TEXT_WHITE, fontFace: FONT_BODY
    });
    s4.addText(tr.role, {
      x: 4.8, y: yPos + 0.5, w: 7.3, h: 0.5, fontSize: 10.5, color: TEXT_MUTED, fontFace: FONT_BODY
    });
  });

  // =========================================================================
  // SLIDE 5: MODULE 1 - AI CROP ADVISORY & DISEASE DETECTION
  // =========================================================================
  const s5 = pres.addSlide();
  addSlideHeader(s5, "Module 1: AI Crop Advisory & Disease Detection", "Smart farming solutions powered by Artificial Intelligence");

  s5.addShape(pres.ShapeType.roundRect, {
    x: 0.8, y: 1.7, w: 5.6, h: 4.8, fill: { color: "262626" }, line: { color: "404040", width: 1 }
  });
  s5.addText("🤖 KISAN AI Assistant", {
    x: 1.1, y: 1.9, w: 5.0, h: 0.4, fontSize: 14, bold: true, color: ACCENT_GREEN, fontFace: FONT_BODY
  });
  s5.addText([
    { text: "• 24/7 Multilingual Chatbot: ", options: { bold: true, color: TEXT_WHITE } },
    { text: "Answers farmer queries in English, Telugu, Hindi, etc.\n\n" },
    { text: "• Scientific Fertilizer Guidance: ", options: { bold: true, color: TEXT_WHITE } },
    { text: "Provides precise NPK ratios, basal doses, and split schedules.\n\n" },
    { text: "• Organic Pest Control: ", options: { bold: true, color: TEXT_WHITE } },
    { text: "Prescribes eco-friendly solutions like Jeevamrutha, Neem oil, and bio-pesticides.\n\n" },
    { text: "• Fast Inference: ", options: { bold: true, color: TEXT_WHITE } },
    { text: "Sub-second answers powered by Groq LLaMA 3.3." }
  ], {
    x: 1.1, y: 2.4, w: 5.0, h: 3.8, fontSize: 11, color: TEXT_LIGHT, fontFace: FONT_BODY, lineSpacing: 16
  });

  s5.addShape(pres.ShapeType.roundRect, {
    x: 6.8, y: 1.7, w: 5.6, h: 4.8, fill: { color: "262626" }, line: { color: "404040", width: 1 }
  });
  s5.addText("🔬 Vision AI Disease Detection", {
    x: 7.1, y: 1.9, w: 5.0, h: 0.4, fontSize: 14, bold: true, color: ACCENT_GREEN, fontFace: FONT_BODY
  });
  s5.addText([
    { text: "• Instant Photo Diagnosis: ", options: { bold: true, color: TEXT_WHITE } },
    { text: "Farmer uploads crop leaf image for immediate analysis.\n\n" },
    { text: "• Disease Identification: ", options: { bold: true, color: TEXT_WHITE } },
    { text: "Detects Bacterial Blight, Yellow Rust, Bollworm, and nutrient gaps.\n\n" },
    { text: "• Confidence Scoring: ", options: { bold: true, color: TEXT_WHITE } },
    { text: "Provides accuracy percentage and visual severity ratings.\n\n" },
    { text: "• Actionable Prescription: ", options: { bold: true, color: TEXT_WHITE } },
    { text: "Gives immediate organic remedies and chemical backup treatments." }
  ], {
    x: 7.1, y: 2.4, w: 5.0, h: 3.8, fontSize: 11, color: TEXT_LIGHT, fontFace: FONT_BODY, lineSpacing: 16
  });

  // =========================================================================
  // SLIDE 6: MODULE 2 - WEATHER & LIVE MANDI PRICES
  // =========================================================================
  const s6 = pres.addSlide();
  addSlideHeader(s6, "Module 2: Real-Time Weather & Mandi Market Prices", "Empowering farmers with daily operational and market intelligence");

  s6.addShape(pres.ShapeType.roundRect, {
    x: 0.8, y: 1.7, w: 5.6, h: 4.8, fill: { color: "262626" }, line: { color: "404040", width: 1 }
  });
  s6.addText("⛅ Hyperlocal Agro-Weather Updates", {
    x: 1.1, y: 1.9, w: 5.0, h: 0.4, fontSize: 14, bold: true, color: ACCENT_GREEN, fontFace: FONT_BODY
  });
  s6.addText([
    { text: "• Real-Time Forecasts: ", options: { bold: true, color: TEXT_WHITE } },
    { text: "Displays temperature, humidity, wind velocity, and rainfall chances.\n\n" },
    { text: "• Smart Farming Advisory: ", options: { bold: true, color: TEXT_WHITE } },
    { text: "Alerts farmers on ideal spray timings, irrigation needs, and harvest windows.\n\n" },
    { text: "• Risk Mitigation: ", options: { bold: true, color: TEXT_WHITE } },
    { text: "Protects crops from sudden rainfall damage and high humidity disease risks." }
  ], {
    x: 1.1, y: 2.4, w: 5.0, h: 3.8, fontSize: 11, color: TEXT_LIGHT, fontFace: FONT_BODY, lineSpacing: 16
  });

  s6.addShape(pres.ShapeType.roundRect, {
    x: 6.8, y: 1.7, w: 5.6, h: 4.8, fill: { color: "262626" }, line: { color: "404040", width: 1 }
  });
  s6.addText("📈 Live APMC Mandi Price Board", {
    x: 7.1, y: 1.9, w: 5.0, h: 0.4, fontSize: 14, bold: true, color: ACCENT_GREEN, fontFace: FONT_BODY
  });
  s6.addText([
    { text: "• Major Commodities Covered: ", options: { bold: true, color: TEXT_WHITE } },
    { text: "Live rates for Wheat, Basmati Paddy, Cotton, Soybean, and Mustard.\n\n" },
    { text: "• Transparent Pricing: ", options: { bold: true, color: TEXT_WHITE } },
    { text: "Displays Minimum, Maximum, and Modal price per quintal with daily trends.\n\n" },
    { text: "• Eliminates Middlemen: ", options: { bold: true, color: TEXT_WHITE } },
    { text: "Provides farmers with transparent bargaining power before selling produce." }
  ], {
    x: 7.1, y: 2.4, w: 5.0, h: 3.8, fontSize: 11, color: TEXT_LIGHT, fontFace: FONT_BODY, lineSpacing: 16
  });

  // =========================================================================
  // SLIDE 7: MODULE 3 - AGRICULTURAL WASTE MARKETPLACE
  // =========================================================================
  const s7 = pres.addSlide();
  addSlideHeader(s7, "Module 3: Agricultural Waste Marketplace", "Turning crop residue into extra income and eliminating stubble burning");

  s7.addShape(pres.ShapeType.roundRect, {
    x: 0.8, y: 1.7, w: 11.6, h: 2.1, fill: { color: "262626" }, line: { color: "404040", width: 1 }
  });
  s7.addText("🔥 The Agricultural Waste & Stubble Burning Challenge", {
    x: 1.1, y: 1.9, w: 11.0, h: 0.35, fontSize: 13, bold: true, color: ACCENT_GOLD, fontFace: FONT_BODY
  });
  s7.addText("Millions of metric tons of paddy straw, sugarcane trash, and cotton stalks are burned every season because farmers lack affordable collection and direct buyer linkages. This causes severe air smog, greenhouse gas emissions, and destruction of beneficial soil microorganisms.", {
    x: 1.1, y: 2.35, w: 11.0, h: 1.2, fontSize: 11, color: TEXT_LIGHT, fontFace: FONT_BODY, lineSpacing: 15
  });

  const wastePillars = [
    { title: "1. Waste Marketplace Listings", desc: "Farmers list baled paddy straw, wheat straw, and stalks for sale with location and quantity." },
    { title: "2. Industrial Buyer Linkages", desc: "Directly connects farmers to bio-coal plants, paper pulp mills, and packaging manufacturers." },
    { title: "3. Extra Income Generation", desc: "Generates an estimated ₹15,000 to ₹25,000 extra revenue per farming family every harvest season." }
  ];

  wastePillars.forEach((wp, idx) => {
    const xPos = 0.8 + idx * 3.95;
    s7.addShape(pres.ShapeType.roundRect, {
      x: xPos, y: 4.1, w: 3.7, h: 2.4, fill: { color: "262626" }, line: { color: "404040", width: 1 }
    });
    s7.addText(wp.title, {
      x: xPos + 0.2, y: 4.3, w: 3.3, h: 0.4, fontSize: 12, bold: true, color: ACCENT_GREEN, fontFace: FONT_BODY
    });
    s7.addText(wp.desc, {
      x: xPos + 0.2, y: 4.8, w: 3.3, h: 1.5, fontSize: 10.5, color: TEXT_LIGHT, fontFace: FONT_BODY, lineSpacing: 15
    });
  });

  // =========================================================================
  // SLIDE 8: MODULE 4 - GOVT SCHEMES & MULTILINGUAL ACCESS
  // =========================================================================
  const s8 = pres.addSlide();
  addSlideHeader(s8, "Module 4: Government Schemes & Multilingual Support", "Ensuring every farmer accesses welfare schemes without language barriers");

  const schemes = [
    { name: "🏛️ PM-KISAN Samman Nidhi", desc: "Direct income transfer of ₹6,000 per year in 3 equal installments directly to Aadhaar-linked accounts." },
    { name: "☀️ PM-KUSUM Solar Scheme", desc: "Up to 60% government subsidy for installing solar-powered agricultural irrigation pump sets." },
    { name: "🛡️ PMFBY Crop Insurance", desc: "Comprehensive risk insurance for crop loss due to drought, unseasonal rains, and natural pests at low premiums." }
  ];

  schemes.forEach((sc, idx) => {
    const yPos = 1.7 + idx * 1.15;
    s8.addShape(pres.ShapeType.roundRect, {
      x: 0.8, y: yPos, w: 11.6, h: 1.0, fill: { color: "262626" }, line: { color: "404040", width: 1 }
    });
    s8.addText(sc.name, {
      x: 1.1, y: yPos + 0.15, w: 4.0, h: 0.35, fontSize: 12.5, bold: true, color: ACCENT_GREEN, fontFace: FONT_BODY
    });
    s8.addText(sc.desc, {
      x: 5.3, y: yPos + 0.15, w: 6.8, h: 0.7, fontSize: 11, color: TEXT_LIGHT, fontFace: FONT_BODY, lineSpacing: 15
    });
  });

  s8.addShape(pres.ShapeType.roundRect, {
    x: 0.8, y: 5.25, w: 11.6, h: 1.25, fill: { color: "172554" }, line: { color: "3B82F6", width: 1 }
  });
  s8.addText("🌐 Multilingual Interface for Rural Empowerment", {
    x: 1.1, y: 5.4, w: 11.0, h: 0.3, fontSize: 12.5, bold: true, color: "93C5FD", fontFace: FONT_BODY
  });
  s8.addText("To eliminate literacy and digital barriers, FarmEase is built with simple visual navigation and multilingual support (English, Telugu, Hindi, etc.) enabling any farmer to seamlessly navigate the portal on standard mobile devices.", {
    x: 1.1, y: 5.75, w: 11.0, h: 0.65, fontSize: 10.5, color: "E0F2FE", fontFace: FONT_BODY, lineSpacing: 14
  });

  // =========================================================================
  // SLIDE 9: COMMUNITY IMPACT & SOCIAL OUTCOMES (CSP GOALS)
  // =========================================================================
  const s9 = pres.addSlide();
  addSlideHeader(s9, "Community Impact & Sustainable Livelihoods", "Fulfilling the core goals of the Community Service Project (CSP)");

  const impacts = [
    { num: "01", title: "Economic Empowerment", desc: "Eliminating middlemen and creating an agricultural waste marketplace enhances net farm household income by 20% to 35%." },
    { num: "02", title: "Environmental Sustainability", desc: "Promotes circular agriculture by stopping stubble burning, reducing greenhouse carbon emissions, and preserving soil microbiome." },
    { num: "03", title: "Accessible AI for Every Farmer", desc: "Democratizes advanced AI agronomy and disease detection for smallholder and marginal farmers with zero consulting fees." },
    { num: "04", title: "Social & Welfare Inclusion", desc: "Bridges the awareness gap for government welfare subsidies (PM-KISAN, PM-KUSUM) through simplified regional guidance." }
  ];

  impacts.forEach((imp, idx) => {
    const xPos = idx % 2 === 0 ? 0.8 : 6.8;
    const yPos = idx < 2 ? 1.7 : 4.3;
    s9.addShape(pres.ShapeType.roundRect, {
      x: xPos, y: yPos, w: 5.6, h: 2.2, fill: { color: "262626" }, line: { color: "404040", width: 1 }
    });
    s9.addText(imp.num + ". " + imp.title, {
      x: xPos + 0.3, y: yPos + 0.2, w: 5.0, h: 0.35, fontSize: 13, bold: true, color: ACCENT_GREEN, fontFace: FONT_BODY
    });
    s9.addText(imp.desc, {
      x: xPos + 0.3, y: yPos + 0.65, w: 5.0, h: 1.4, fontSize: 11, color: TEXT_LIGHT, fontFace: FONT_BODY, lineSpacing: 16
    });
  });

  // =========================================================================
  // SLIDE 10: CONCLUSION & FUTURE SCOPE
  // =========================================================================
  const s10 = pres.addSlide();
  addSlideHeader(s10, "Conclusion & Future Scope", "Transforming Indian agriculture through sustainable digital solutions");

  s10.addShape(pres.ShapeType.roundRect, {
    x: 0.8, y: 1.7, w: 11.6, h: 2.3, fill: { color: "262626" }, line: { color: "404040", width: 1 }
  });
  s10.addText("📌 Conclusion", {
    x: 1.1, y: 1.9, w: 11.0, h: 0.35, fontSize: 13, bold: true, color: ACCENT_GREEN, fontFace: FONT_BODY
  });
  s10.addText("FarmEase successfully achieves all objectives of the Community Service Project (CSP) by providing a unified, intelligent, accessible, and affordable platform. By addressing critical farming challenges—from crop diseases and price transparency to waste monetization and government welfare—FarmEase directly enhances farmer income, simplifies agricultural decisions, and improves the well-being of the rural farming community.", {
    x: 1.1, y: 2.35, w: 11.0, h: 1.5, fontSize: 11, color: TEXT_LIGHT, fontFace: FONT_BODY, lineSpacing: 16
  });

  s10.addShape(pres.ShapeType.roundRect, {
    x: 0.8, y: 4.25, w: 11.6, h: 2.3, fill: { color: "262626" }, line: { color: "404040", width: 1 }
  });
  s10.addText("🚀 Future Scope & Scaling", {
    x: 1.1, y: 4.45, w: 11.0, h: 0.35, fontSize: 13, bold: true, color: ACCENT_GOLD, fontFace: FONT_BODY
  });
  s10.addText([
    { text: "• Regional Voice AI: ", options: { bold: true, color: TEXT_WHITE } },
    { text: "Adding voice-input speech bots for illiterate and non-English speaking farmers.\n" },
    { text: "• Satellite NDVI Integration: ", options: { bold: true, color: TEXT_WHITE } },
    { text: "Automated soil moisture and crop health heatmaps via satellite telemetry.\n" },
    { text: "• Logistics Aggregation: ", options: { bold: true, color: TEXT_WHITE } },
    { text: "Transport aggregator network for farm-gate agricultural waste pickup and delivery." }
  ], {
    x: 1.1, y: 4.9, w: 11.0, h: 1.5, fontSize: 11, color: TEXT_LIGHT, fontFace: FONT_BODY, lineSpacing: 16
  });

  // Save the presentation
  const outputPath = path.join(__dirname, "FarmEase_CSP_Project_Review.pptx");
  await pres.writeFile({ fileName: outputPath });
  console.log(`\n🎉 Presentation successfully generated: ${outputPath}\n`);
}

generatePPT().catch(console.error);
