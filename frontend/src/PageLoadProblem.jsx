import { Component } from 'react';
import { t } from './i18n.js';
import { ErrorCard } from './states.jsx';

// When a page's code still can't load: say so in place of the page, with a
// way to try again, instead of a blank screen. Going to another address
// (``where``) tries again.
export default class PageLoadProblem extends Component {
  constructor(props) {
    super(props);
    this.state = { failed: false };
  }

  static getDerivedStateFromError() {
    return { failed: true };
  }

  componentDidUpdate(before) {
    if (this.state.failed && before.where !== this.props.where) this.setState({ failed: false });
  }

  render() {
    if (!this.state.failed) return this.props.children;
    return (
      <ErrorCard
        message={t("This page couldn't load. The server may have just been updated.")}
        onRetry={() => window.location.reload()}
      />
    );
  }
}
