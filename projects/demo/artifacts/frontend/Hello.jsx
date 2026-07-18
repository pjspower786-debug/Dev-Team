export default function Hello() {
  const [message, setMessage] = useState(null);
  // fetch('/hello') against the mock server during development
  return <div>{message || 'Loading...'}</div>;
}
