import Layout from '../components/Layout/Layout'
import RequestForm from '../components/RequestForm/RequestForm'

export default function NewRequest() {
  return (
    <Layout
      title="New Request"
      subtitle="Provision Azure infrastructure without writing code"
    >
      <div className="max-w-3xl mx-auto">
        <RequestForm />
      </div>
    </Layout>
  )
}
