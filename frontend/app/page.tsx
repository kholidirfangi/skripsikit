import Footer from "@/components/Footer";
import Header from "@/components/Headers";
import Hero from "@/components/Hero";
import PDFTools from "@/components/PDFtools";
import SkripsiKitTool from "@/components/SkripsikitTools";

export default function Home() {
  return (
    <div className="min-h-screen bg-linear-to-b from-blue-50 to-emerald-50">
      <Header />
      <Hero />
      <SkripsiKitTool />
      <PDFTools />
      <Footer />
    </div>
  );
}
