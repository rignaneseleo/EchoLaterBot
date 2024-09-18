import { useState } from 'react'
import { Button } from "@/components/ui/button"
import { Card, CardContent } from "@/components/ui/card"
import { HourglassIcon, MessageSquareIcon, ShuffleIcon, LockIcon, GithubIcon, TwitterIcon } from "lucide-react"
import { motion } from "framer-motion"

export default function Component() {
  const [isHovered, setIsHovered] = useState(false)

  return (
    <div className="min-h-screen bg-gray-900 text-gray-100">
      <div className="container mx-auto px-4 py-16">
        {/* Header */}
        <header className="text-center mb-20">
          <motion.div
            initial={{ opacity: 0, y: -50 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.5 }}
          >
            <HourglassIcon className="mx-auto h-20 w-20 text-blue-400 mb-6" />
            <h1 className="text-5xl font-bold mb-4 bg-clip-text text-transparent bg-gradient-to-r from-blue-400 to-green-400">
              Effortless Reminders, Randomly Delivered
            </h1>
            <p className="text-xl text-gray-400 mb-8 max-w-2xl mx-auto">
              Send text, audio, or images. Receive it back randomly in 1 to 48 hours. No stress, full privacy.
            </p>
            <Button 
              className="bg-blue-500 hover:bg-blue-600 text-white font-bold py-3 px-8 rounded-full text-lg transition duration-300 transform hover:scale-105"
              onMouseEnter={() => setIsHovered(true)}
              onMouseLeave={() => setIsHovered(false)}
            >
              {isHovered ? "Let's Go!" : "Try on Telegram"}
            </Button>
          </motion.div>
        </header>

        {/* Features */}
        <motion.div 
          className="grid grid-cols-1 md:grid-cols-3 gap-8 mb-20"
          initial={{ opacity: 0, y: 50 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.5, delay: 0.2 }}
        >
          <FeatureCard
            icon={<MessageSquareIcon className="h-10 w-10 text-blue-400" />}
            title="Send Anything"
            description="Text, audio, or images - we've got you covered."
          />
          <FeatureCard
            icon={<ShuffleIcon className="h-10 w-10 text-green-400" />}
            title="Random Delivery"
            description="Get your reminder back in 1 to 48 hours."
          />
          <FeatureCard
            icon={<LockIcon className="h-10 w-10 text-purple-400" />}
            title="Never Stored"
            description="Your messages are deleted after delivery."
          />
        </motion.div>

        {/* Privacy Section */}
        <motion.div 
          className="text-center mb-20"
          initial={{ opacity: 0, y: 50 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.5, delay: 0.4 }}
        >
          <LockIcon className="mx-auto h-16 w-16 text-gray-400 mb-6" />
          <h2 className="text-3xl font-semibold mb-4">Your Data is Safe</h2>
          <p className="text-gray-400 max-w-xl mx-auto">We prioritize your privacy. Messages are processed securely and never stored long-term.</p>
        </motion.div>

        {/* Footer */}
        <footer className="text-center text-gray-400">
          <div className="mb-6">
            <a href="#" className="text-blue-400 hover:text-blue-300 mr-6 transition duration-300">Credits</a>
            <a href="#" className="text-blue-400 hover:text-blue-300 transition duration-300">Report Issues</a>
          </div>
          <div className="flex justify-center space-x-6">
            <a href="#" className="text-gray-500 hover:text-gray-300 transition duration-300">
              <GithubIcon className="h-6 w-6" />
              <span className="sr-only">GitHub</span>
            </a>
            <a href="#" className="text-gray-500 hover:text-gray-300 transition duration-300">
              <TwitterIcon className="h-6 w-6" />
              <span className="sr-only">Twitter</span>
            </a>
          </div>
        </footer>
      </div>
    </div>
  )
}

function FeatureCard({ icon, title, description }) {
  return (
    <Card className="bg-gradient-to-br from-gray-800 to-gray-900 border-none overflow-hidden group hover:shadow-lg transition duration-300">
      <CardContent className="p-6 relative">
        <div className="absolute inset-0 bg-gradient-to-br from-blue-500/10 to-purple-500/10 opacity-0 group-hover:opacity-100 transition duration-300"></div>
        <h3 className="text-xl font-semibold mb-2 bg-clip-text text-transparent bg-gradient-to-r from-blue-400 to-purple-400">{title}</h3>
        <div className="mb-4 transform group-hover:scale-110 transition duration-300">{icon}</div>
        <p className="text-gray-400 relative z-10">{description}</p>
      </CardContent>
    </Card>
  )
}